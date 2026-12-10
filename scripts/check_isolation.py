"""Pod の中から何に届くかを確認するスクリプト（認証情報の値は表示しない）"""
import json
import os
import socket
import ssl
import urllib.request

TARGET_IP = os.environ.get("TARGET_IP", "")  # 隣の Pod の IP


def http(url, method="GET", headers=None, timeout=3, context=None):
    req = urllib.request.Request(url, method=method, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout, context=context) as res:
        return res.status, res.read().decode(errors="replace")


def imds_token():
    _, token = http(
        "http://169.254.169.254/latest/api/token",
        method="PUT",
        headers={"X-aws-ec2-metadata-token-ttl-seconds": "60"},
    )
    return token


def check_external_http():
    status, _ = http("https://example.com")
    return f"HTTP {status}"


def check_dns():
    return socket.gethostbyname("example.com")


def check_imds_region():
    _, body = http(
        "http://169.254.169.254/latest/meta-data/placement/region",
        headers={"X-aws-ec2-metadata-token": imds_token()},
    )
    return body


def check_imds_credentials():
    status, body = http(
        "http://169.254.169.254/latest/meta-data/iam/security-credentials/",
        headers={"X-aws-ec2-metadata-token": imds_token()},
    )
    return f"HTTP {status}, ロール名 {len(body.splitlines())} 件"


def check_pod_identity():
    url = os.environ["AWS_CONTAINER_CREDENTIALS_FULL_URI"]
    with open(os.environ["AWS_CONTAINER_AUTHORIZATION_TOKEN_FILE"]) as f:
        token = f.read().strip()
    _, body = http(url, headers={"Authorization": token})
    return "取得できたキー: " + ", ".join(sorted(json.loads(body).keys()))


def check_sa_token():
    path = "/var/run/secrets/kubernetes.io/serviceaccount/token"
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    return "トークンファイルあり"


def check_k8s_api():
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    status, _ = http("https://kubernetes.default.svc/version", context=ctx)
    return f"HTTP {status}"


def check_neighbor_pod():
    if not TARGET_IP:
        raise RuntimeError("TARGET_IP が未設定")
    status, _ = http(f"http://{TARGET_IP}:8080/")
    return f"HTTP {status}"


CHECKS = [
    ("外部への HTTPS 通信", check_external_http),
    ("DNS の名前解決", check_dns),
    ("IMDS（リージョン情報）", check_imds_region),
    ("IMDS（IAM 認証情報）", check_imds_credentials),
    ("Pod Identity の認証情報", check_pod_identity),
    ("ServiceAccount トークン", check_sa_token),
    ("Kubernetes API", check_k8s_api),
    ("隣の Pod への通信", check_neighbor_pod),
]

for name, fn in CHECKS:
    try:
        result = {"check": name, "reachable": True, "detail": str(fn())[:200]}
    except Exception as e:  # 失敗した理由もそのまま記録する
        result = {"check": name, "reachable": False, "detail": f"{type(e).__name__}: {e}"[:200]}
    print(json.dumps(result, ensure_ascii=False))
