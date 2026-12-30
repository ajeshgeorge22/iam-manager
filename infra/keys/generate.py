"""Create the lab's own keys inside Docker volumes. Existing keys are kept. Nothing is written to the repository."""

import datetime as dt
import os
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, rsa
from cryptography.x509.oid import NameOID

NOW = dt.datetime.now(dt.UTC)
APP = 10001


def pem(key) -> bytes:
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())


def write(path: Path, data: bytes, *, secret: bool, owner: int = 0) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    os.chown(path, owner, owner)
    path.chmod(0o400 if secret else 0o444)


def certificate(name: str, key, issuer: x509.Certificate | None, issuer_key, *, ca: bool, days: int) -> x509.Certificate:
    subject = x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Northstar Lab"), x509.NameAttribute(NameOID.COMMON_NAME, name)])
    builder = (
        x509.CertificateBuilder().subject_name(subject).issuer_name(issuer.subject if issuer else subject).public_key(key.public_key())
        .serial_number(x509.random_serial_number()).not_valid_before(NOW - dt.timedelta(minutes=5)).not_valid_after(NOW + dt.timedelta(days=days))
        .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True)
        .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=ca, crl_sign=ca, content_commitment=False, key_encipherment=False, data_encipherment=False,
                                     key_agreement=False, encipher_only=False, decipher_only=False), critical=True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
    )
    if ca and issuer is None and name == "Lab root":
        builder = builder.add_extension(x509.SubjectAlternativeName([x509.UniformResourceIdentifier("spiffe://northstar.example")]), critical=False)
    return builder.sign(issuer_key, hashes.SHA256())


def bundle_key() -> None:
    private = Path("/keys/bundle/private.pem")
    config = Path("/keys/opa/config.yaml")
    if private.exists() and config.exists():
        return
    key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    write(private, pem(key), secret=True, owner=APP)
    public = key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    indented = "\n".join("      " + line for line in public.strip().splitlines())
    write(config, f"""services:
  promoter:
    url: http://promoter:8000
bundles:
  retail:
    service: promoter
    resource: /bundles/retail.tar.gz
    persist: true
    polling: {{min_delay_seconds: 2, max_delay_seconds: 4}}
    signing: {{keyid: release}}
persistence_directory: /state
keys:
  release:
    algorithm: RS256
    key: |
{indented}
decision_logs:
  console: true
""".encode(), secret=False)


def spire_keys() -> None:
    root = Path("/keys/spire")
    if (root / "node.key").exists():
        return
    ca_key, node_ca_key, node_key = (ec.generate_private_key(ec.SECP256R1()) for _ in range(3))
    ca = certificate("Lab root", ca_key, None, ca_key, ca=True, days=365)
    node_ca = certificate("Lab nodes", node_ca_key, None, node_ca_key, ca=True, days=365)
    node = certificate("docker-host", node_key, node_ca, node_ca_key, ca=False, days=90)
    for name, cert in (("root-ca", ca), ("node-ca", node_ca), ("node", node)):
        write(root / f"{name}.crt", cert.public_bytes(serialization.Encoding.PEM), secret=False)
    write(root / "root-ca.key", pem(ca_key), secret=True)
    write(root / "node.key", pem(node_key), secret=True)


def anchor_key() -> None:
    private = Path("/keys/anchor/private.pem")
    if not private.exists():
        write(private, pem(ed25519.Ed25519PrivateKey.generate()), secret=True, owner=APP)


bundle_key()
spire_keys()
anchor_key()
for folder in ("/state", "/bundles", "/anchors"):
    if Path(folder).is_dir():
        os.chown(folder, APP, APP)
print("keys ready")
