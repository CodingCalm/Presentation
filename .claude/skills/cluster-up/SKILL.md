---
name: cluster-up
description: Show the runbook to start the local minikube cluster for Stage 3 (start, verify nodes, ingress, /etc/hosts, apply manifests). Use when the user types /cluster-up or wants to bring the Kubernetes cluster up. Shows commands for the owner to run — does NOT run infra commands itself.
---

# Bring the minikube cluster up (runbook)

Infra commands are the owner's to run (project rule 8). **Do not execute these**
with Bash — print them with short explanations so the owner runs them.

Project dir: `/home/user/repos/Presentation`. Manifests in `k8s/`.

Show the owner these steps, in order:

1. Start (or resume) the cluster:
   ```bash
   minikube start           # resumes the existing 3-node profile
   # first time only: minikube start --nodes 3 --driver kvm2
   ```
2. Check all 3 nodes are Ready:
   ```bash
   kubectl get nodes
   ```
3. Make sure ingress is on (idempotent — survives stop/start):
   ```bash
   minikube addons enable ingress
   minikube addons enable csi-hostpath-driver   # storage for Redis (default one lacks multi-node support)
   ```
4. The VM IP can change across restarts — check it and fix /etc/hosts if needed:
   ```bash
   minikube ip
   grep presentation.local /etc/hosts
   # if the IP differs, update the line (sudo) to: <new-ip> presentation.local
   ```
5. Only if the cluster was deleted (not just stopped), re-create the Secret and apply:
   ```bash
   kubectl create secret generic presentation-secrets --from-env-file=.env
   kubectl apply -f k8s/
   ```
   After a plain `minikube stop`, the objects are still there — skip this.
6. Open http://presentation.local

Remind the owner: after `stop` the app comes back by itself; only after
`minikube delete` do they need step 5.
