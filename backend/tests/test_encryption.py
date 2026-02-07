"""
Unit Tests for Encryption Service

Tests:
- Encrypt/decrypt round-trip
- Dictionary encryption/decryption
- Error handling
"""

import pytest
import os
from unittest.mock import patch, MagicMock


class TestFernetEncryption:
    """Tests for Fernet encryption (development mode)"""
    
    @pytest.fixture(autouse=True)
    def setup_encryption(self):
        """Set up encryption with a test key"""
        from cryptography.fernet import Fernet
        
        # Generate a valid Fernet key
        test_key = Fernet.generate_key().decode()
        
        with patch.dict(os.environ, {
            "ENCRYPTION_KEY": test_key,
            "USE_AWS_KMS": "false"
        }):
            # Import fresh to get new instance
            from connector.encryption import EncryptionService
            self.encryption = EncryptionService()
            yield
    
    def test_encrypt_decrypt_roundtrip(self):
        """Encrypted data should decrypt to original"""
        plaintext = "sensitive_data_123"
        
        encrypted = self.encryption.encrypt(plaintext)
        decrypted = self.encryption.decrypt(encrypted)
        
        assert decrypted == plaintext
    
    def test_encrypt_returns_different_value(self):
        """Encrypted value should be different from plaintext"""
        plaintext = "sensitive_data_123"
        
        encrypted = self.encryption.encrypt(plaintext)
        
        assert encrypted != plaintext
        assert len(encrypted) > 0
    
    def test_encrypt_same_input_different_output(self):
        """Same plaintext should produce different ciphertext (due to IV)"""
        plaintext = "sensitive_data_123"
        
        encrypted1 = self.encryption.encrypt(plaintext)
        encrypted2 = self.encryption.encrypt(plaintext)
        
        # Fernet uses random IV, so outputs should differ
        assert encrypted1 != encrypted2
    
    def test_encrypt_dict_roundtrip(self):
        """Dictionary should encrypt and decrypt correctly"""
        data = {
            "host": "https://example.com",
            "token": "secret_token_123",
            "catalog": "my_catalog"
        }
        
        encrypted = self.encryption.encrypt_dict(data)
        decrypted = self.encryption.decrypt_dict(encrypted)
        
        assert decrypted == data
    
    def test_encrypt_dict_with_special_chars(self):
        """Dictionary with special characters should work"""
        data = {
            "password": "p@$$w0rd!#$%",
            "url": "https://example.com/path?query=value&other=123",
            "unicode": "日本語テスト"
        }
        
        encrypted = self.encryption.encrypt_dict(data)
        decrypted = self.encryption.decrypt_dict(encrypted)
        
        assert decrypted == data
    
    def test_encrypt_empty_string(self):
        """Empty string should encrypt and decrypt"""
        encrypted = self.encryption.encrypt("")
        decrypted = self.encryption.decrypt(encrypted)
        
        assert decrypted == ""
    
    def test_encrypt_long_string(self):
        """Long string should encrypt and decrypt"""
        # Create a long string (10KB)
        plaintext = "x" * 10240
        
        encrypted = self.encryption.encrypt(plaintext)
        decrypted = self.encryption.decrypt(encrypted)
        
        assert decrypted == plaintext


class TestEncryptionServiceInitialization:
    """Tests for encryption service initialization"""
    
    def test_init_with_key(self):
        """Should initialize with provided key"""
        from cryptography.fernet import Fernet
        test_key = Fernet.generate_key().decode()
        
        with patch.dict(os.environ, {
            "ENCRYPTION_KEY": test_key,
            "USE_AWS_KMS": "false"
        }):
            from connector.encryption import EncryptionService
            service = EncryptionService()
            
            assert service.use_kms is False
    
    def test_init_without_key_generates_ephemeral(self):
        """Should generate ephemeral key if not provided"""
        with patch.dict(os.environ, {
            "USE_AWS_KMS": "false"
        }, clear=True):
            # Remove ENCRYPTION_KEY if it exists
            os.environ.pop("ENCRYPTION_KEY", None)
            
            from connector.encryption import EncryptionService
            service = EncryptionService()
            
            # Should still work (ephemeral key generated)
            encrypted = service.encrypt("test")
            decrypted = service.decrypt(encrypted)
            assert decrypted == "test"


class TestCredentialsEncryption:
    """Integration tests for credential storage encryption"""
    
    @pytest.fixture(autouse=True)
    def setup_encryption(self):
        """Set up encryption with a test key"""
        from cryptography.fernet import Fernet
        test_key = Fernet.generate_key().decode()
        
        with patch.dict(os.environ, {
            "ENCRYPTION_KEY": test_key,
            "USE_AWS_KMS": "false"
        }):
            from connector.encryption import EncryptionService
            self.encryption = EncryptionService()
            yield
    
    def test_databricks_credentials_encryption(self):
        """Databricks credentials should encrypt/decrypt correctly"""
        creds = {
            "host": "https://workspace.cloud.databricks.com",
            "token": "dapi_abc123xyz789",
            "catalog": "samples"
        }
        
        encrypted = self.encryption.encrypt_dict(creds)
        
        # Encrypted should not contain plaintext values
        assert "dapi_abc123xyz789" not in encrypted
        assert "workspace.cloud.databricks.com" not in encrypted
        
        # Should decrypt correctly
        decrypted = self.encryption.decrypt_dict(encrypted)
        assert decrypted == creds
    
    def test_snowflake_credentials_encryption(self):
        """Snowflake credentials should encrypt/decrypt correctly"""
        creds = {
            "account": "abc12345.us-east-1",
            "user": "admin",
            "password": "super_secret_password!",
            "database": "PRODUCTION_DB",
            "schema_name": "PUBLIC",
            "warehouse": "COMPUTE_WH"
        }
        
        encrypted = self.encryption.encrypt_dict(creds)
        
        # Encrypted should not contain plaintext values
        assert "super_secret_password!" not in encrypted
        assert "admin" not in encrypted
        
        # Should decrypt correctly
        decrypted = self.encryption.decrypt_dict(encrypted)
        assert decrypted == creds
