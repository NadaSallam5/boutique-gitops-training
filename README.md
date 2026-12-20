# Online Boutique – GitOps Delivery with Jenkins and Argo CD

This repository is the **desired state** of the Online Boutique application running on Kubernetes (minikube). Jenkins builds and publishes the `frontend` image, then hands the release over to this repo. Argo CD watches this repo and makes the cluster match it.

- **App repo (source code):** https://github.com/NadaSallam5/boutique
- **GitOps repo (this repo):** https://github.com/NadaSallam5/boutique-gitops-training
- **Image registry:** Docker Hub, `nadakhaled55/frontend`
- **Cluster / namespace:** minikube / `boutique`
- **Argo CD application:** `boutique` (Argo CD v3.6.6, UI at `http://localhost:8081`)
- **Jenkins job:** `frontend` (`http://localhost:8080/job/frontend`)

## Ground rules

- There is **one** Argo CD Application, named `boutique`. Never run two Applications over the same resources.
- Helm mode is used: change the running app by editing `environments/dev/values.yaml` (image tags, replicas) or the chart in `charts/boutique/`.
- The namespace and Secrets are provisioned administratively and are not managed by Git.
- Do not edit the cluster by hand. Argo CD self-heal reverts manual changes (tested: `replicas` edited to 12 was reverted to 2).

---

## 1. Architecture

```mermaid
flowchart LR
    Dev([Developer]) -->|git push| AppRepo[(App repo<br/>NadaSallam5/boutique)]
    AppRepo -->|checkout| Jenkins[Jenkins<br/>job: frontend]
    Jenkins -->|push image :TAG| Hub[(Docker Hub<br/>nadakhaled55/frontend)]
    Jenkins -->|push branch<br/>image-frontend-TAG| GitOps[(GitOps repo<br/>boutique-gitops-training)]
    GitOps -->|Pull Request merged to main| Main[main branch]
    Main -->|watched / auto sync| Argo[Argo CD<br/>app: boutique]
    Argo -->|renders Helm chart<br/>+ environments/dev/values.yaml| K8s[minikube<br/>namespace: boutique]
    K8s -->|pulls image :TAG| Hub
    Argo -. self-heal and prune .-> K8s
```

Argo CD renders `charts/boutique` with `environments/dev/values.yaml` and applies the result to the `boutique` namespace. The cluster pulls the image tag named in `values.yaml` from Docker Hub.

## 2. Pipeline

```mermaid
flowchart LR
    A[Checkout SCM] --> B[Checkout]
    B --> C[Test]
    C --> D[Build image]
    D --> E[Scan image]
    E --> F[Push image<br/>to Docker Hub]
    F --> G[Update GitOps repo<br/>branch + values.yaml tag]
    G --> H[Post Actions<br/>docker rmi local image]
    G -.->|human step| PR[Review and merge PR]
    PR --> Sync[Argo CD syncs main]
```

| Stage | What it does |
|---|---|
| Checkout SCM / Checkout | Fetches the app repo and the commit being built. |
| Test | Runs the service tests. |
| Build image | Builds the image, tagged with the short commit SHA (for example `4052891`). |
| Scan image | Scans the built image before it is pushed. |
| Push image | Pushes `nadakhaled55/frontend:<tag>` to Docker Hub. |
| Update GitOps repo | Creates branch `image-frontend-<tag>` in this repo, changes `frontend.image.tag` in `environments/dev/values.yaml`, and commits as `frontend: image tag <tag>`. |
| Post Actions | Removes the local image (`docker rmi nadakhaled55/frontend:<tag> \|\| true`). |

## 3. Jenkins-to-GitOps handoff

Jenkins never touches the cluster. Its only output is a **Git change** in this repo:

1. Jenkins pushes the image to Docker Hub first, so the tag exists before anything references it.
2. Jenkins pushes the branch `image-frontend-<tag>` with a one-line change to `environments/dev/values.yaml`:
   ```yaml
   frontend:
     image:
       repository: nadakhaled55/frontend
       tag: <tag>
   ```
3. A person opens the pull request (GitHub shows **Compare & pull request**), reviews the one-line diff, and merges it into `main`.
4. Argo CD sees the new commit on `main` and, because auto sync is enabled, applies it to the cluster.

The pull request is the approval gate and the audit trail: every release is a reviewed, revertible commit.

---

## 4. Where the important files live

| Path | Purpose |
|---|---|
| `environments/dev/values.yaml` | Dev values: image tags, replicas. **Jenkins edits this file.** |
| `charts/boutique/Chart.yaml`, `values.yaml` | The Helm chart and its defaults. |
| `charts/boutique/templates/` | Numbered manifests: Deployments, Services, Ingress, NetworkPolicies, and so on. |
| `argocd/applications/` | The Argo CD `Application` manifest for `boutique`. |
| `edit.py` | Helper script from the initial import of the existing Boutique state. |
| Jenkinsfile (in the app repo) | Defines the pipeline stages above. |

## 5. Setup

**Prerequisites:** minikube, kubectl, Docker, Jenkins (with Docker available to the agent), Argo CD installed in the cluster, a Docker Hub account, and a GitHub token with push access to this repo.

1. **Start the cluster and create the namespace**
   ```bash
   minikube start
   kubectl create namespace boutique
   ```
   Create any required Secrets in `boutique` manually. They are not stored in Git.
2. **Open Argo CD**
   ```bash
   kubectl port-forward svc/argocd-server -n argocd 8081:443
   ```
   Then browse to `http://localhost:8081`.
3. **Register the application** (once)
   ```bash
   kubectl apply -f argocd/applications/helm.yaml
   ```
   The Application points at this repo, branch `main`, chart path `charts/boutique`, values file `environments/dev/values.yaml`, destination namespace `boutique`, with auto sync enabled.
4. **Configure Jenkins**
   - Add credentials for GitHub (id `github-credentials`) and Docker Hub.
   - Create the pipeline job `frontend` from the app repo's Jenkinsfile.

## 6. Running a release

1. Merge the code change in the app repo.
2. In Jenkins, run the `frontend` job and wait for all stages to turn green.
3. In this repo, open the pull request from `image-frontend-<tag>`, check that only the tag line changed, and merge it.
4. Watch Argo CD: the app moves to **Syncing**, then **Synced** and **Healthy**.

## 7. Verifying a release

Work down this list. A release is good only when every line is true.

| Check | How |
|---|---|
| Build passed | Jenkins build is green through *Update GitOps repo*. |
| Image exists | The tag is listed in Docker Hub under `nadakhaled55/frontend`. |
| Git has the new tag | The merged commit changed `tag:` in `environments/dev/values.yaml`. |
| Argo CD is in sync | App shows **Synced** and **Healthy**; *Last Sync* shows the merge commit. |
| No drift | In Argo CD, the **Diff** tab for `frontend` is empty. |
| Right image running | See the command below. |

```bash
kubectl -n boutique get deploy frontend \
  -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}'
kubectl -n boutique rollout status deploy/frontend
kubectl -n boutique get pods
```

The image printed must match the tag you released, and all frontend pods must be `Running` and ready.

## 8. Recovering from a failed release

**Example from this project:** a commit set the frontend image to `bad tag`. Argo CD synced it automatically; the new pod failed with `InvalidImageName` and the app became **Degraded**. The old pods kept serving traffic while the new pod could not start.

**Option A – Revert in Git (permanent, preferred)**

```bash
git pull
git revert <bad-commit>      # for example 290692a
git push
```

Argo CD syncs the revert and the app returns to **Synced** and **Healthy**.

**Option B – Roll back in Argo CD (fast but temporary)**

1. Rollback needs auto sync off. In **Details → Sync Policy**, disable auto sync.
2. Open **History and Rollback**, find the last good revision (for example `f281c5a`), click the three-dot menu, then **Rollback**.
3. Check that the cluster runs the old image (Diff tab: live shows the good tag, desired shows the bad one).
4. The app will show **OutOfSync** because Git still holds the bad commit. Fix Git (Option A, or correct the tag in `values.yaml`), sync, and only then re-enable auto sync. Re-enabling it earlier redeploys the bad version.

**Other situations**

| Symptom | Likely cause | Action |
|---|---|---|
| Pod in `ImagePullBackOff` / `InvalidImageName` | Tag missing in Docker Hub or malformed | Fix the tag in `values.yaml` or push the image, then sync. |
| Jenkins fails at *Update GitOps repo* | Token expired or no push access | Refresh the GitHub credential and rerun. |
| App **OutOfSync** after a manual `kubectl` change | Manual drift | Self-heal reverts it; or click **Sync**. |
| Deleted file still in cluster | Prune did not run | Sync with **Prune** enabled (tested with `step5-prune-demo.yaml`). |

---

## 9. What was tested

- **Auto sync:** merging a values change deployed it without a manual sync.
- **Self-heal:** editing frontend `replicas` to 12 in the live manifest was reverted to the Git value (2).
- **Pruning:** adding and then deleting `charts/boutique/templates/step5-prune-demo.yaml` created and then removed the ConfigMap.
- **Failure and rollback:** the `bad tag` incident above, recovered with Argo CD rollback.

## 10. Known limitations

- **Only the `frontend` service** has a pipeline. Other services use fixed image tags.
- **Argo CD rollback is temporary** and requires disabling auto sync; Git remains the source of truth.
