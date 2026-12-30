#!/bin/sh
# Operator setup only. Never run this from the application or an agent.
set -eu
umask 077
lab="$HOME/.local/share/opspilot-lab"
case "${1:-reader}" in
    reader) identity=opspilot-monitor; name=reader ;;
    executor) identity=opspilot-executor; name=executor ;;
    *) echo "Expected reader or executor." >&2; exit 1 ;;
esac
admin() {
    "$lab/bin/kubectl" --kubeconfig "$lab/admin.conf" --context kind-opspilot-lab "$@"
}
server=$(admin config view --minify -o jsonpath='{.clusters[0].cluster.server}')
case "$server" in
    https://127.0.0.1:*) ;;
    *) echo "Expected the local kind API." >&2; exit 1 ;;
esac
ca=$(admin config view --minify --raw -o jsonpath='{.clusters[0].cluster.certificate-authority-data}')
token=$(admin -n opspilot-lab create token "$identity" --duration=8h)
test -n "$token" && test -n "$ca" || exit 1
file=$(mktemp "$lab/$name.XXXXXX")
cat > "$file" <<EOF
apiVersion: v1
kind: Config
current-context: kind-opspilot-lab
clusters:
  - name: kind-opspilot-lab
    cluster:
      server: $server
      certificate-authority-data: $ca
contexts:
  - name: kind-opspilot-lab
    context:
      cluster: kind-opspilot-lab
      namespace: opspilot-lab
      user: $identity
users:
  - name: $identity
    user:
      token: $token
EOF
mv "$file" "$lab/$name.conf"
