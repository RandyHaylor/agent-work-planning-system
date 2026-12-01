"""client_credentials: the install's capture (quote) key, in the OS keyring or a sealed file (build log #157)."""
from .credential_store_selection import ENV_CAPTURE_SECRET, UnavailableClientCredentials, client_credentials_for
from .interface import ClientCredentialsInterface
from .keyring_client_credentials import KeyringClientCredentials
from .sealed_file_client_credentials import SealedFileClientCredentials

__all__ = ["ClientCredentialsInterface", "ENV_CAPTURE_SECRET", "KeyringClientCredentials",
           "SealedFileClientCredentials", "UnavailableClientCredentials", "client_credentials_for"]
