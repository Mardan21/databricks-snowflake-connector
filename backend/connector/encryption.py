"""
Encryption Service - Protect credentials at rest

SECURITY ARCHITECTURE:
- Production: Use AWS KMS (Key Management Service)
  - Keys never leave AWS
  - Automatic rotation
  - Audit logs in CloudTrail
  
- Development: Use Fernet (symmetric encryption)
  - Single key in environment variable
  - Simple, secure for local dev

WHY NOT STORE KEYS IN CODE: If attacker gets your code, they
shouldn't get your encryption keys. Keys must be separate.
"""

import os
import json
import base64
from typing import Dict, Any, Optional
from cryptography.fernet import Fernet


class EncryptionService:
    """
    Handles encryption/decryption of sensitive data
    
    USAGE:
    encryption = EncryptionService()
    
    # Encrypt user credentials
    creds = {"host": "...", "token": "..."}
    encrypted = encryption.encrypt(json.dumps(creds))
    
    # Store in database
    credential.encrypted_data = encrypted
    
    # Later, decrypt for use
    decrypted = encryption.decrypt(credential.encrypted_data)
    creds = json.loads(decrypted)
    """
    
    def __init__(self):
        use_kms = os.getenv("USE_AWS_KMS", "false").lower() == "true"
        
        if use_kms:
            self._init_kms()
        else:
            self._init_fernet()
    
    def _init_kms(self):
        """
        Initialize AWS KMS encryption
        
        SETUP REQUIRED:
        1. Create KMS key in AWS console
        2. Set IAM permissions for your app
        3. Set AWS_KMS_KEY_ID environment variable
        
        COST: ~$1/month per key + $0.03 per 10,000 requests
        """
        try:
            import boto3
            self.use_kms = True
            self.kms_client = boto3.client('kms', region_name=os.getenv('AWS_REGION', 'us-east-1'))
            self.key_id = os.getenv('AWS_KMS_KEY_ID')
            
            if not self.key_id:
                raise ValueError("AWS_KMS_KEY_ID environment variable required for KMS encryption")
            
            print(f"[Encryption] Initialized with AWS KMS (key: {self.key_id[:8]}...)")
        except ImportError:
            print("[Encryption] WARNING: boto3 not available, falling back to Fernet")
            self._init_fernet()
    
    def _init_fernet(self):
        """
        Initialize Fernet (symmetric) encryption for development
        
        SETUP:
        1. Generate a key: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
        2. Set ENCRYPTION_KEY environment variable
        
        SECURITY: Key must be 32 url-safe base64-encoded bytes
        """
        self.use_kms = False
        key = os.getenv('ENCRYPTION_KEY')
        
        if not key:
            # Generate ephemeral key for development (WARNING: Lost on restart!)
            print("[Encryption] WARNING: No ENCRYPTION_KEY set, generating ephemeral key")
            print("[Encryption] To persist, set ENCRYPTION_KEY environment variable")
            key = Fernet.generate_key().decode()
            # Store it so it persists within this process
            os.environ['ENCRYPTION_KEY'] = key
        
        self.cipher = Fernet(key.encode())
        print("[Encryption] Initialized with Fernet (development mode)")
    
    def encrypt(self, plaintext: str) -> str:
        """
        Encrypt plaintext string
        
        Args:
            plaintext: Data to encrypt (usually JSON string)
        
        Returns:
            Base64-encoded ciphertext (safe to store in database)
        
        IMPLEMENTATION NOTE: We always return base64-encoded strings
        so the output is database-safe (no special characters).
        """
        if self.use_kms:
            response = self.kms_client.encrypt(
                KeyId=self.key_id,
                Plaintext=plaintext.encode('utf-8')
            )
            ciphertext = base64.b64encode(response['CiphertextBlob']).decode('utf-8')
        else:
            ciphertext = self.cipher.encrypt(plaintext.encode('utf-8')).decode('utf-8')
        
        return ciphertext
    
    def decrypt(self, ciphertext: str) -> str:
        """
        Decrypt ciphertext back to plaintext
        
        Args:
            ciphertext: Base64-encoded encrypted data from database
        
        Returns:
            Original plaintext string
        
        SECURITY: This method should ONLY be called when credentials
        are actually needed (just-in-time decryption). Don't decrypt
        and cache in memory!
        """
        if self.use_kms:
            ciphertext_blob = base64.b64decode(ciphertext)
            response = self.kms_client.decrypt(
                CiphertextBlob=ciphertext_blob
            )
            plaintext = response['Plaintext'].decode('utf-8')
        else:
            plaintext = self.cipher.decrypt(ciphertext.encode('utf-8')).decode('utf-8')
        
        return plaintext
    
    def encrypt_dict(self, data: Dict[str, Any]) -> str:
        """
        Convenience method: encrypt a dictionary
        
        USAGE:
        creds = {"host": "...", "token": "..."}
        encrypted = encryption.encrypt_dict(creds)
        """
        return self.encrypt(json.dumps(data))
    
    def decrypt_dict(self, ciphertext: str) -> Dict[str, Any]:
        """
        Convenience method: decrypt to dictionary
        
        USAGE:
        creds = encryption.decrypt_dict(credential.encrypted_data)
        host = creds['host']
        """
        plaintext = self.decrypt(ciphertext)
        return json.loads(plaintext)


# Global instance (initialized once on app startup)
# Lazy initialization to avoid startup issues
_encryption_service: Optional[EncryptionService] = None


def get_encryption_service() -> EncryptionService:
    """Get or create the global encryption service instance."""
    global _encryption_service
    if _encryption_service is None:
        _encryption_service = EncryptionService()
    return _encryption_service


# For backwards compatibility
encryption_service = property(lambda self: get_encryption_service())
