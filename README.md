# Online Boutique desired state

ONE Application named boutique. Start with plain.yaml; later UPDATE the same Application with helm.yaml. Never run two Applications over these resources. Namespace/Secrets remain administratively provisioned. No pruning until every diff is reviewed.

Raw mode: edit manifests/plain. Helm mode: edit environments/dev/values.yaml. Never edit both expecting both to deploy.
