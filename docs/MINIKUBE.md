# Run the POC in Minikube

## Prerequisites

- Docker Desktop or another local container runtime
- Minikube
- kubectl
- At least 4 CPUs and 6 GB memory available to Minikube

Verify:

```bash
docker version
minikube version
kubectl version --client
```

## 1. Start Minikube

```bash
minikube start --cpus=4 --memory=6144 --disk-size=20g
kubectl get nodes
```

## 2. Build the images

From the repository root:

```bash
docker build -t meridian-backend:1.4.0 ./backend
docker build --build-arg VITE_API_BASE_URL=/api/v1 -t meridian-frontend:1.4.0 ./frontend
```

Load them into Minikube:

```bash
minikube image load meridian-backend:1.4.0
minikube image load meridian-frontend:1.4.0
minikube image ls | grep meridian
```

Alternatively, build directly in Minikube's Docker daemon:

```bash
eval "$(minikube docker-env)"
docker build -t meridian-backend:1.4.0 ./backend
docker build --build-arg VITE_API_BASE_URL=/api/v1 -t meridian-frontend:1.4.0 ./frontend
```

## 3. Validate and deploy manifests

```bash
kubectl kustomize k8s/base >/tmp/meridian-rendered.yaml
kubectl apply --dry-run=client -k k8s/base
kubectl apply -k k8s/base
```

Wait for startup:

```bash
kubectl -n meridian-poc rollout status deployment/meridian-backend --timeout=180s
kubectl -n meridian-poc rollout status deployment/meridian-frontend --timeout=180s
kubectl -n meridian-poc get pods,svc,pvc
```

The backend init container runs `alembic upgrade head` before the API starts.

## 4. Open the application

On many Docker Desktop setups, `minikube ip` NodePorts are not reachable from the Mac host. Prefer one of:

```bash
# Recommended on Docker Desktop
kubectl -n meridian-poc port-forward service/meridian-frontend 5173:8080
# then open http://127.0.0.1:5173
```

Or let Minikube create a tunnel URL:

```bash
minikube service meridian-frontend -n meridian-poc --url
```

Open the returned URL. The frontend proxies `/api/v1` to the backend service.

For direct backend access:

```bash
kubectl -n meridian-poc port-forward service/backend 8000:8000
```

Then verify:

```bash
curl http://localhost:8000/api/v1/health/live
curl http://localhost:8000/api/v1/health/ready
curl http://localhost:8000/api/v1/system/info
```

## 5. Inspect migrations and logs

```bash
kubectl -n meridian-poc logs deployment/meridian-backend -c migrate
kubectl -n meridian-poc logs deployment/meridian-backend -c backend --tail=200
kubectl -n meridian-poc logs deployment/meridian-frontend --tail=100
```

## 6. Validate persistence

Upload a demo receipt, then restart the backend:

```bash
kubectl -n meridian-poc rollout restart deployment/meridian-backend
kubectl -n meridian-poc rollout status deployment/meridian-backend
```

The receipt and SQLite database should remain because `/app/data` is mounted from the PVC.

## 7. Clean up

```bash
kubectl delete -k k8s/base
minikube stop
```

To remove all local POC data:

```bash
minikube delete
```

## Troubleshooting

### `ImagePullBackOff`

Confirm images are loaded:

```bash
minikube image ls | grep meridian
```

The manifests use `imagePullPolicy: IfNotPresent`.

### PVC remains Pending

Check the storage class:

```bash
kubectl get storageclass
kubectl -n meridian-poc describe pvc meridian-data
```

### Migration init container fails

```bash
kubectl -n meridian-poc describe pod -l app=meridian-backend
kubectl -n meridian-poc logs deployment/meridian-backend -c migrate
```

### Frontend loads but API calls fail

```bash
kubectl -n meridian-poc get endpoints backend
kubectl -n meridian-poc exec deployment/meridian-frontend -- wget -qO- http://backend:8000/api/v1/health/ready
```
