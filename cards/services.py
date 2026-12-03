"""Business logic for Bitnob-issued virtual cards.

request_card is gated on KYC approval (kyc.services.get_verification) and
the user's transaction PIN (same 4-digit PIN crypto/gift cards already
use — no separate card PIN concept, per product decision). fund_card
follows crypto/orders.py's discipline for money that leaves the building:
debit the internal NGN wallet first, refund only if the external call
demonstrably failed before anything moved on Bitnob's side.
"""

from __future__ import annotations

import base64
import json
import logging
import secrets
import time
from decimal import ROUND_DOWN, Decimal

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings
from django.db import transaction

from kyc import services as kyc_services
from kyc.models import KycStatus
from wallet.services import WalletServiceError, credit_wallet, debit_wallet

from . import bitnob
from .bitnob import BitnobError
from .models import (
    CardLog,
    CardStatus,
    CardTransaction,
    CardTransactionStatus,
    CardTransactionType,
    VirtualCard,
)

logger = logging.getLogger(__name__)

MICRO_PER_UNIT = Decimal('1000000')

# Bitnob's minimum amount for POST /api/cards; charged to the user's NGN
# wallet and loaded as the card's opening balance.
CARD_OPENING_USD = Decimal('2')

# Bitnob also takes this from the company USDT balance per card created
# ($4 required for a $2 card); passed on to the user, not loaded on the card.
CARD_CREATION_FEE_USD = Decimal('2')


class CardServiceError(Exception):
    """Domain error with a machine-readable code and HTTP status."""

    def __init__(self, message: str, code: str = 'error', status: int = 400):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status = status


def _bitnob_failure(exc: BitnobError, message: str) -> CardServiceError:
    """A short company USDT balance is an ops problem, not the user's: hide
    the balance figures from them and flag it loudly in the server log."""
    if exc.error_code == 'COMPANY_INSUFFICIENT_BALANCE':
        logger.error('Bitnob company USDT balance too low — top it up: %s', exc.message)
        return CardServiceError(
            'Card services are temporarily unavailable. Please try again later.',
            code='cards_unavailable',
            status=503,
        )
    return CardServiceError(message, code='bitnob_unreachable', status=502)


def micro_to_decimal(value: str | int) -> Decimal:
    """'5000000' -> Decimal('5.00'). The one place this conversion lives."""
    return (Decimal(str(value)) / MICRO_PER_UNIT).quantize(Decimal('0.01'))


def decimal_to_micro(value: Decimal) -> int:
    """Decimal('5.00') -> 5000000."""
    return int((value * MICRO_PER_UNIT).to_integral_value(rounding=ROUND_DOWN))


def _check_transaction_pin(user, pin: str) -> None:
    if not user.has_transaction_pin:
        raise CardServiceError('Set a transaction PIN before requesting a card.', code='pin_not_set')
    if not user.check_transaction_pin(pin):
        raise CardServiceError('Incorrect transaction PIN.', code='invalid_pin', status=401)


def _log(card: VirtualCard, event: str, detail: str = '') -> None:
    CardLog.objects.create(card=card, event=event, detail=detail)


def _card_reference() -> str:
    return f'CARD-{int(time.time() * 1000)}-{secrets.token_hex(3)}'


def _transaction_reference(prefix: str) -> str:
    return f'{prefix}-{int(time.time() * 1000)}-{secrets.token_hex(3)}'


def get_card(user) -> VirtualCard | None:
    return VirtualCard.objects.filter(user=user).first()


def _local_phone_number(phone: str) -> str:
    """User.phone is stored normalized as local digits (e.g. '08012345678',
    see accounts.services.normalize_phone) — Bitnob wants the number
    without the leading trunk '0' or country code (e.g. '8012345678')."""
    digits = phone or ''
    if digits.startswith('0'):
        digits = digits[1:]
    return digits


def _split_name(user, verification) -> tuple[str, str]:
    """Bitnob requires both first_name and last_name. Prefers the KYC name,
    falls back to the account name; a single-word name is rejected here
    rather than sending Bitnob a made-up surname."""
    for candidate in (verification.full_name, user.full_name):
        parts = (candidate or '').split()
        if len(parts) >= 2:
            return parts[0], ' '.join(parts[1:])
    raise CardServiceError(
        'Your profile needs both a first and last name before a card can be issued.',
        code='name_incomplete',
    )


def _customer_payload(user, verification, address: str) -> dict:
    """Builds Bitnob's nested `customer` object from data already collected
    during KYC — no separate re-entry of identity fields."""
    # Bitnob card KYC accepts 'bvn' and 'nin' natively for Nigerian customers.
    id_type_map = {'nin': 'nin', 'bvn': 'bvn'}
    first_name, last_name = _split_name(user, verification)
    return {
        'customer_type': 'individual',
        'first_name': first_name,
        'last_name': last_name,
        'email': user.email,
        'phone_number': _local_phone_number(user.phone),
        'dial_code': '+234',
        'date_of_birth': verification.date_of_birth or '1990-01-01',
        'id_type': id_type_map.get(verification.id_type, 'national_id'),
        'id_number': verification.id_number,
        'line1': address or 'Not provided',
        'city': 'Lagos',
        'state': 'Lagos',
        'postal_code': '100001',
        'country': 'NGA',
    }


def list_occupations() -> list[dict]:
    """Bitnob's occupation codes as [{code, name}]. The response shape isn't
    documented precisely, so accept a bare list or one nested under `data`
    (optionally `occupations`), of strings or {code|id|value, name|label}."""
    try:
        payload = bitnob.get_kyc_occupations()
    except BitnobError as exc:
        raise _bitnob_failure(exc, f'Could not load occupations: {exc.message}')

    items = payload.get('data', payload) if isinstance(payload, dict) else payload
    if isinstance(items, dict):
        items = items.get('occupations', items.get('items', []))

    result = []
    for item in items or []:
        if isinstance(item, str):
            result.append({'code': item, 'name': item.replace('_', ' ').title()})
        elif isinstance(item, dict):
            code = item.get('code') or item.get('id') or item.get('value') or item.get('soc_code')
            name = next(
                (
                    item[k]
                    for k in ('name', 'label', 'title', 'occupation', 'description', 'display_name')
                    if isinstance(item.get(k), str) and item[k] and item[k] != code
                ),
                None,
            )
            if name is None:
                # Unknown field names: take any other non-empty string value.
                name = next(
                    (v for k, v in item.items() if isinstance(v, str) and v and v != code),
                    code,
                )
            if code:
                result.append({'code': str(code), 'name': str(name)})
    if result and all(o['code'] == o['name'] for o in result):
        logger.warning('Bitnob occupations have no readable names; first raw item: %r', items[0])
    return result


def _ensure_card_kyc(user, customer: dict, profile: dict) -> str:
    """Runs Bitnob card KYC and returns the approved Bitnob customer id.
    Re-submitting for the same email is safe (Bitnob merges by email), so a
    user whose check was still pending can simply retry."""
    try:
        payload = bitnob.initiate_card_kyc(customer=customer, profile=profile)
    except BitnobError as exc:
        logger.warning('Bitnob card KYC failed for user %s: %s', user.pk, exc.message)
        raise _bitnob_failure(exc, f'Card verification failed: {exc.message}')

    data = payload.get('data') or {}
    status = data.get('normalized_status') or data.get('status') or ''
    customer_id = data.get('customer_id', '')

    if status == 'approved' and customer_id:
        return customer_id
    if status == 'rejected':
        raise CardServiceError(
            'Your card verification was rejected. Please contact support.',
            code='card_kyc_rejected',
        )
    raise CardServiceError(
        'Your card verification is in progress. Please try again in a few minutes.',
        code='card_kyc_pending',
        status=409,
    )


@transaction.atomic
def request_card(user, *, pin: str, address: str = '', kyc_profile: dict | None = None) -> VirtualCard:
    _check_transaction_pin(user, pin)

    if VirtualCard.objects.filter(user=user).exists():
        raise CardServiceError('You already have a virtual card.', code='card_exists')

    verification = kyc_services.get_verification(user)
    if verification is None or verification.status != KycStatus.APPROVED:
        raise CardServiceError(
            'Complete identity verification before requesting a card.', code='kyc_not_approved'
        )

    # Built before the card row exists so a validation failure (e.g. missing
    # last name) leaves nothing behind.
    customer = _customer_payload(user, verification, address)

    # Bitnob refuses card creation until the cardholder has gone through its
    # own card KYC. Done before any wallet debit so a pending/failed check
    # costs the user nothing.
    bitnob_customer_id = _ensure_card_kyc(user, customer, kyc_profile or {})

    # The user pays the creation fee plus Bitnob's $2 minimum, which becomes
    # the card's opening balance. No explicit refund path: a Bitnob failure
    # raises inside this atomic block and rolls the debit back.
    charge_ngn = (
        (CARD_OPENING_USD + CARD_CREATION_FEE_USD) * settings.BITNOB_NGN_PER_USD
    ).quantize(Decimal('0.01'))
    try:
        debit_wallet(user, charge_ngn)
    except WalletServiceError as exc:
        if exc.code == 'insufficient_balance':
            raise CardServiceError(
                f'You need ₦{charge_ngn:,} in your wallet to create a card: a '
                f'${CARD_CREATION_FEE_USD} card fee plus a ${CARD_OPENING_USD} opening balance.',
                code='insufficient_balance',
            )
        raise CardServiceError(exc.message, code=exc.code, status=exc.status)

    reference = _card_reference()
    card = VirtualCard.objects.create(user=user, reference=reference, status=CardStatus.PENDING)

    try:
        payload = bitnob.create_card(
            amount_micro=decimal_to_micro(CARD_OPENING_USD),
            currency='USD',
            name=verification.full_name or user.full_name or user.email,
            reference=reference,
            customer_id=bitnob_customer_id,
        )
    except BitnobError as exc:
        _log(card, 'bitnob_error', exc.message)
        raise _bitnob_failure(exc, f'Could not create card: {exc.message}')

    data = (payload.get('data') or {}).get('card') or {}
    card.bitnob_card_id = data.get('id', '')
    card.bitnob_customer_id = data.get('customer_id', '')
    card.status = data.get('status', CardStatus.PENDING)
    card.created_status = data.get('created_status', '')
    card.card_brand = data.get('card_brand', '')
    card.masked_pan = data.get('masked_pan', '')
    card.cardholder_name = data.get('name', '')
    card.balance_usd_micro = str(data.get('balance_amount', '0'))
    card.raw_response = payload
    card.save()

    CardTransaction.objects.create(
        card=card,
        reference=_transaction_reference('OPEN'),
        type=CardTransactionType.FUNDING,
        status=CardTransactionStatus.COMPLETED,
        amount_usd_micro=str(decimal_to_micro(CARD_OPENING_USD)),
        fee_usd_micro=str(decimal_to_micro(CARD_CREATION_FEE_USD)),
        ngn_amount=charge_ngn,
        description='Card fee and opening balance on card creation',
    )

    _log(card, 'card_requested', f'bitnob_card_id={card.bitnob_card_id}, charged ₦{charge_ngn}')
    return card


_ENCRYPTION_ALGORITHM = 'RSA-OAEP-256+AES-256-GCM'


def _decrypt_card_details(encrypted: dict) -> dict:
    if encrypted.get('algorithm') != _ENCRYPTION_ALGORITHM:
        raise ValueError('unexpected encryption algorithm')
    private_key = serialization.load_pem_private_key(
        settings.BITNOB_CARD_PRIVATE_KEY_PEM.encode(), password=None
    )
    aes_key = private_key.decrypt(
        base64.b64decode(encrypted['encrypted_key']),
        padding.OAEP(
            mgf=padding.MGF1(algorithm=hashes.SHA256()), algorithm=hashes.SHA256(), label=None
        ),
    )
    raw = base64.b64decode(encrypted['encrypted_data'])
    # Layout: nonce (12 bytes) | ciphertext | tag (16 bytes).
    return json.loads(AESGCM(aes_key).decrypt(raw[:12], raw[12:], None))


def reveal_card_details(user, card: VirtualCard, *, pin: str) -> dict:
    """PIN-gated full card details. The decrypted payload is returned to the
    caller and never logged or stored (Bitnob/PCI requirement) — error paths
    below log only the card id."""
    _check_transaction_pin(user, pin)

    if card.status not in (CardStatus.ACTIVE, CardStatus.FROZEN) or not card.bitnob_card_id:
        raise CardServiceError('Your card is not ready yet.', code='card_not_ready')

    if not settings.BITNOB_CARD_PRIVATE_KEY_PEM:
        logger.error('BITNOB_CARD_PRIVATE_KEY_PEM is not set; run manage.py setup_card_encryption')
        raise CardServiceError(
            'Card details are temporarily unavailable.', code='details_unavailable', status=503
        )

    try:
        payload = bitnob.get_secure_details(card.bitnob_card_id)
    except BitnobError as exc:
        logger.error('Bitnob secure details failed for card %s: %s', card.pk, exc.message)
        raise _bitnob_failure(exc, 'Could not load card details. Please try again.')

    encrypted = (payload.get('data') or {}).get('encrypted_details') or {}
    try:
        details = _decrypt_card_details(encrypted)
    except Exception as exc:
        # No exception text: it could echo key material or plaintext. The
        # class name, key length and response field names are safe to log.
        logger.error(
            'Could not decrypt card details for card %s: %s; algorithm=%r fields=%s pem_len=%d '
            'pem_has_header=%s',
            card.pk,
            type(exc).__name__,
            encrypted.get('algorithm'),
            sorted(encrypted),
            len(settings.BITNOB_CARD_PRIVATE_KEY_PEM),
            settings.BITNOB_CARD_PRIVATE_KEY_PEM.startswith('-----BEGIN PRIVATE KEY-----'),
        )
        raise CardServiceError(
            'Card details are temporarily unavailable.', code='details_unavailable', status=503
        )

    return {
        'card_number': details.get('card_number', ''),
        'cvv': details.get('cvv', ''),
        'expiry_month': str(details.get('expiry_month', '')),
        'expiry_year': str(details.get('expiry_year', '')),
        'name': details.get('name', '') or card.cardholder_name,
    }


def sync_card_status(card: VirtualCard) -> VirtualCard:
    """Polls Bitnob for the latest provisioning/status state — used by
    GET /api/cards/status/ instead of a webhook receiver in this pass."""
    if not card.bitnob_card_id:
        return card

    try:
        payload = bitnob.get_card(card.bitnob_card_id)
    except BitnobError as exc:
        _log(card, 'bitnob_error', f'sync failed: {exc.message}')
        return card

    data = (payload.get('data') or {}).get('card') or {}
    if not data:
        return card

    card.status = data.get('status', card.status)
    card.created_status = data.get('created_status', card.created_status)
    card.masked_pan = data.get('masked_pan', card.masked_pan)
    card.card_brand = data.get('card_brand', card.card_brand)
    card.balance_usd_micro = str(data.get('balance_amount', card.balance_usd_micro))
    card.raw_response = payload
    card.save()
    return card


def _adjust_card_balance(user, card: VirtualCard, *, ngn_amount: Decimal, type_: str) -> CardTransaction:
    if card.status != CardStatus.ACTIVE:
        raise CardServiceError('Card is not active.', code='card_not_active')

    usd_amount = ngn_amount / settings.BITNOB_NGN_PER_USD
    amount_micro = decimal_to_micro(usd_amount)
    if amount_micro <= 0:
        raise CardServiceError('Amount too small.', code='amount_too_low')

    reference = _transaction_reference('FUND' if type_ == 'fund' else 'WD')

    if type_ == 'fund':
        try:
            debit_wallet(user, ngn_amount)
        except WalletServiceError as exc:
            raise CardServiceError(exc.message, code=exc.code, status=exc.status)

    card_tx = CardTransaction.objects.create(
        card=card,
        reference=reference,
        type=CardTransactionType.FUNDING if type_ == 'fund' else CardTransactionType.WITHDRAWAL,
        amount_usd_micro=str(amount_micro),
        ngn_amount=ngn_amount,
        description=f'{type_} via Crownex wallet',
    )

    try:
        payload = bitnob.fund_or_withdraw(
            card.bitnob_card_id, amount_micro=amount_micro, type_=type_, reference=reference
        )
    except BitnobError as exc:
        card_tx.status = CardTransactionStatus.FAILED
        card_tx.save(update_fields=['status', 'updated_at'])
        if type_ == 'fund':
            credit_wallet(user, ngn_amount)
            _log(card, 'fund_failed_refunded', f'{exc.message} — ₦{ngn_amount} refunded to wallet.')
        else:
            _log(card, 'withdraw_failed', exc.message)
        raise _bitnob_failure(exc, f'Card {type_} failed: {exc.message}')

    tx_data = (payload.get('data') or {}).get('transaction') or {}
    card_tx.bitnob_transaction_id = tx_data.get('id', '')
    card_tx.fee_usd_micro = str(tx_data.get('fee_amount', ''))
    card_tx.status = {
        'pending': CardTransactionStatus.PENDING,
        'completed': CardTransactionStatus.COMPLETED,
        'failed': CardTransactionStatus.FAILED,
    }.get(tx_data.get('status', 'pending'), CardTransactionStatus.PENDING)
    card_tx.save()

    _log(card, f'{type_}_requested', f'₦{ngn_amount} -> {amount_micro} micro-units')
    return card_tx


def fund_card(user, card: VirtualCard, *, ngn_amount: Decimal, pin: str) -> CardTransaction:
    _check_transaction_pin(user, pin)
    return _adjust_card_balance(user, card, ngn_amount=ngn_amount, type_='fund')


def withdraw_card(user, card: VirtualCard, *, ngn_amount: Decimal, pin: str) -> CardTransaction:
    _check_transaction_pin(user, pin)
    return _adjust_card_balance(user, card, ngn_amount=ngn_amount, type_='withdraw')


def freeze_card(card: VirtualCard) -> VirtualCard:
    try:
        bitnob.update_status(card.bitnob_card_id, 'frozen')
    except BitnobError as exc:
        raise CardServiceError(f'Could not freeze card: {exc.message}', code='bitnob_unreachable', status=502)
    card.status = CardStatus.FROZEN
    card.save(update_fields=['status', 'updated_at'])
    _log(card, 'frozen', 'Frozen by user.')
    return card


def unfreeze_card(card: VirtualCard) -> VirtualCard:
    try:
        bitnob.update_status(card.bitnob_card_id, 'active')
    except BitnobError as exc:
        raise CardServiceError(f'Could not unfreeze card: {exc.message}', code='bitnob_unreachable', status=502)
    card.status = CardStatus.ACTIVE
    card.save(update_fields=['status', 'updated_at'])
    _log(card, 'unfrozen', 'Unfrozen by user.')
    return card


def terminate_card(user, card: VirtualCard, *, reason: str, pin: str) -> VirtualCard:
    _check_transaction_pin(user, pin)
    try:
        bitnob.terminate_card(card.bitnob_card_id, reason)
    except BitnobError as exc:
        if exc.error_code == 'CARD_TERMINATION_COOLDOWN':
            raise CardServiceError(
                'This card was created less than 24 hours ago. Freeze it instead '
                'until the cooldown period has passed.',
                code='termination_cooldown',
            )
        raise CardServiceError(f'Could not terminate card: {exc.message}', code='bitnob_unreachable', status=502)

    card.status = CardStatus.TERMINATED
    card.save(update_fields=['status', 'updated_at'])
    _log(card, 'terminated', reason)
    return card


def list_transactions(card: VirtualCard):
    return card.transactions.all()[:50]
