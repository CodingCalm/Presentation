---
name: cluster-down
description: Show the runbook to stop the local minikube cluster for Stage 3, explaining stop vs delete. Use when the user types /cluster-down or wants to bring the Kubernetes cluster down. Shows commands for the owner to run — does NOT run infra commands itself.
---

# Bring the minikube cluster down (runbook)

Infra commands are the owner's to run (project rule 8). **Do not execute these** —
print them with explanations.

Show the owner both options and let them choose:

- **Pause for the day (keeps everything, fast to resume):**
  ```bash
  minikube stop
  ```
  The VM shuts down but the cluster, your manifests and the Secret are all kept.
  Next time `/cluster-up` → `minikube start` brings it back as it was.

- **Wipe it completely (starts fresh next time):**
  ```bash
  minikube delete
  ```
  Removes the whole cluster and everything in it. Next `/cluster-up` must
  re-create the Secret and re-apply `k8s/` (step 5 there).

Recommend `minikube stop` for everyday use; `delete` only to start clean.
