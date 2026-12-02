"""
Generate an RSA-2048 PKCS#8 key pair for Snowflake key-pair authentication.

Usage:
    python scripts/generate_snowflake_keys.py

Outputs:
    - keys/snowflake_rsa_key.p8   (private key — keep secret, git-ignored)
    - keys/snowflake_rsa_key.pub  (public key)
    - Prints the single-line public key for Snowflake DDL / ALTER USER
      and the TOML-ready private_key value for .streamlit/secrets.toml.
"""

from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa


def main():
    keys_dir = Path(__file__).resolve().parent.parent / "keys"
    keys_dir.mkdir(exist_ok=True)

    private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
    )

    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")

    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("utf-8")

    priv_path = keys_dir / "snowflake_rsa_key.p8"
    pub_path = keys_dir / "snowflake_rsa_key.pub"
    priv_path.write_text(private_pem, encoding="utf-8")
    pub_path.write_text(public_pem, encoding="utf-8")

    pub_oneline = "".join(
        line.strip()
        for line in public_pem.splitlines()
        if not line.startswith("-----")
    )

    print(f"Private key saved to: {priv_path}")
    print(f"Public key saved to:  {pub_path}\n")
    print("1) Run this in Snowsight (or paste into sql/snowflake_ddl.sql):")
    print(f"   ALTER USER AUTOEXPENSE_SVC SET RSA_PUBLIC_KEY = '{pub_oneline}';\n")
    print("2) Paste this into [snowflake] in .streamlit/secrets.toml (and Streamlit Cloud Secrets):")
    print('private_key = """')
    print(private_pem.strip())
    print('"""')


if __name__ == "__main__":
    main()
