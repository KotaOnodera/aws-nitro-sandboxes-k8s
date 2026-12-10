# aws-nitro-sandboxes-k8s

AWS Nitro Sandboxes を EKS で試すための Kubernetes のマニフェストです。Kustomize でビルドします。

Zenn の記事「クラウドでもマシンを分割してセキュアにコードを試す」で使います。EKS クラスターなどの AWS リソースは、[aws-nitro-sandboxes-cdk](https://github.com/KotaOnodera/aws-nitro-sandboxes-cdk) で作成します。

## 作成するリソース

| overlay | 作るもの | 使う検証 |
| --- | --- | --- |
| `overlays/comparison` | Namespace `nitro-demo`、ServiceAccount `demo-sa`、比較用の Pod 3つ | 検証①・③・④ |
| `overlays/host-access` | 設定ミス（`hostPID: true` と `hostPath: /`）を想定した Pod 2つ | 検証② |

比較用の Pod は、次の設定だけが違います。それ以外の設定は共通です。

| Pod | `runtimeClassName` | `sandbox.amazonaws.com/network-isolated` |
| --- | --- | --- |
| `baseline` | なし（通常のコンテナ） | なし |
| `sandbox` | `isolated-sandbox` | なし |
| `sandbox-offline` | `isolated-sandbox` | `"true"`（ネットワークデバイスなし） |
| `host-access-baseline` | なし（通常のコンテナ） | なし |
| `host-access-sandbox` | `isolated-sandbox` | なし |

## ディレクトリ構成

```text
base/                       Namespace と ServiceAccount
components/
  isolated-sandbox/         Pod に runtimeClassName: isolated-sandbox を付ける
  network-isolated/         Pod にネットワークを外すアノテーションを付ける
pods/
  template/                 比較用の Pod の共通部分
  baseline/                 template をそのまま使う
  sandbox/                  template + isolated-sandbox
  sandbox-offline/          template + isolated-sandbox + network-isolated
host-access/
  template/                 設定ミスを想定した Pod の共通部分
  baseline/                 template をそのまま使う
  sandbox/                  template + isolated-sandbox
overlays/
  comparison/               base と比較用の Pod 3つをまとめる
  host-access/              設定ミスを想定した Pod 2つをまとめる
scripts/
  check_isolation.py        Pod の中から何に届くかを確かめるスクリプト（検証③）
```

Pod の共通部分は `template/` に1つだけ書き、違いは Kustomize の Component で足しています。そのため、Pod どうしの違いは `components/` を見れば分かります。

## 前提条件

- `kubectl` 1.27 以上（Kustomize を内蔵しているもの）
- AWS アカウントが有料プランであること
- [aws-nitro-sandboxes-cdk](https://github.com/KotaOnodera/aws-nitro-sandboxes-cdk) で東京リージョン（`ap-northeast-1`）に AWS リソースを作成し、`kubectl` でクラスターに接続できること

無料プランのアカウントでは、Nitro Sandboxes が使うインスタンス（c・m・r の第5世代以降）を起動できません。Auto Mode がノードを作れず、Pod が `Pending` のままになります。NodeClaim の状態には `FreeTierIneligible` と表示されます。

クラスターへの接続は、次のコマンドで設定します。クラスター名は CDK の設定ファイルの `clusterName` です。

```bash
aws eks update-kubeconfig --region ap-northeast-1 --name nitro-sandboxes-demo
```

ServiceAccount `demo-sa` への Pod Identity の関連付けは、CDK のリポジトリで先に作ってあります。このリポジトリで ServiceAccount を作ると、そのまま使えるようになります。

## 使い方

### ビルド結果を確認する

```bash
kubectl kustomize overlays/comparison
kubectl kustomize overlays/host-access
```

単体の `kustomize` を使う場合は `kustomize build overlays/comparison` です。

### 比較用の Pod を作成する

```bash
kubectl apply -k overlays/comparison
kubectl get pods -n nitro-demo -o wide
```

Auto Mode がノードを用意するまで、数分かかります。

### Pod の中から何に届くかを確かめる

`scripts/check_isolation.py` は、外部への通信、DNS、IMDS、Pod Identity、ServiceAccount トークン、Kubernetes API、隣の Pod への通信を順に試し、届いたかどうかを1行ずつ JSON で出力します。認証情報の値そのものは表示しません。Python 3 の標準ライブラリだけで動くので、Pod に送って実行します。

```bash
TARGET_IP=$(kubectl get pod baseline -n nitro-demo -o jsonpath='{.status.podIP}')

for pod in baseline sandbox sandbox-offline; do
  echo "== ${pod}"
  kubectl exec -i -n nitro-demo "${pod}" -- \
    env TARGET_IP="${TARGET_IP}" python3 - < scripts/check_isolation.py
done
```

`TARGET_IP` には、隣の Pod への通信を確かめる相手として `baseline` の IP アドレスを渡します。

### 設定ミスを想定した Pod を作成する

Namespace を作るため、先に `overlays/comparison` を適用しておきます。

```bash
kubectl apply -k overlays/host-access
```

検証が終わったら削除します。

```bash
kubectl delete -k overlays/host-access
```

## 後片付け

Namespace ごと削除します。

```bash
kubectl delete -k overlays/comparison
```

AWS リソースは、CDK のリポジトリで `npx cdk destroy` を実行して削除します。

## 注意

`overlays/host-access` の Pod は、ノードのプロセスとファイルが見えてしまう設定です。検証用のクラスター以外では使わないでください。
