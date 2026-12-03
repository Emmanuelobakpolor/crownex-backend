"""One-time setup: generate an RSA key pair, register the public half with
Bitnob, and print the private half to store as BITNOB_CARD_PRIVATE_KEY_PEM.

The private key is shown once and not saved anywhere by this command.
Re-running replaces the key at Bitnob, so details can no longer be decrypted
with the old one.
"""

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from django.core.management.base import BaseCommand, CommandError

from cards import bitnob


class Command(BaseCommand):
    help = 'Generate and register the RSA key used to decrypt Bitnob card details.'

    def handle(self, *args, **options):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        public_pem = key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        ).decode()
        private_pem = key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ).decode()

        try:
            bitnob.register_encryption_key(public_pem)
        except bitnob.BitnobError as exc:
            raise CommandError(f'Bitnob rejected the key: {exc.message}')

        self.stdout.write(self.style.SUCCESS('Public key registered with Bitnob.'))
        self.stdout.write('\nSet this environment variable (keep it secret, shown only once):\n')
        self.stdout.write('BITNOB_CARD_PRIVATE_KEY_PEM=' + private_pem.strip().replace('\n', '\\n'))
