# Deployment: validation

How each acceptance criterion in [spec.md](spec.md) is checked, and the results.
The examples are in the spec; this file says where each one runs.

## Checks

- **Laptop:** docker commands on the built image. Free, except DP-3 (~$0.003).
- **Cluster:** `kubectl` and curl from the laptop, with
  `KUBECONFIG=~/.kube/neuro-rag.yaml`. Each q01 request ~$0.003.
- **Eval:** the laptop's eval and search script against the deployed Qdrant
  through `kubectl port-forward svc/qdrant 6334:6333`.
- **GitHub:** the Actions tab.

| Criterion | Kind | Check |
|---|---|---|
| DP-1 | laptop | the image loads both models with `--network none` |
| DP-2 | laptop | no `.env` in `/app`; no "sk-ant"/"sk-lf" in `docker history` or `docker image inspect` |
| DP-3 | laptop | `docker run` with `.env`; `/health` and q01 |
| DP-4 | cluster | `kubectl get pods`: both `1/1 Running` |
| DP-5 | cluster | `points_count` 4313 through the port-forward |
| DP-6 | cluster | `/health` and q01 on `http://<VM_IP>` |
| DP-7 | cluster | ports 6333 and 8000 closed from outside |
| DP-8 | eval | `compare_search.py` on the deployed index; dense rows' `chunk_ids` and all rows' hits against 2026-11-04's |
| DP-9 | cluster | delete both pods; count and q01 again |
| DP-10 | eval | `eval.run --name deployed` (after a top-up) |
| DP-11 | cluster | 20 fast `/health` calls; some `429` |
| DP-12 | Langfuse | DP-6's trace |
| DP-13 | GitHub | a push to `v3`; the run is green |

## Results

| Date | Version | Result | Notes |
|---|---|---|---|
| 2026-11-16 | v3, uncommitted | spec written, choices 1–12 accepted | not built yet |
| 2026-11-17 | v3, uncommitted | DP-1, DP-2, DP-3 passed on the laptop | image `neuro-rag-api:local`, built from `requirements.lock` |

### 2026-11-17 details (the image, on the laptop)

- **Versions:** inside the image, anthropic 1.8.0, langfuse 4.17.0, langchain-core 1.6.5,
  fastapi 0.141.1, qdrant-client 1.19.1, the laptop's (choice 12).
- **DP-1:** both models load with `--network none`.
- **DP-2:** no `.env` in `/app`; no "sk-ant" or "sk-lf" in `docker history` or `docker image inspect`.
- **DP-3:** `/health` ok; q01 got a 200 with three sentences cited `[1]`, PMC6226095 page 6.
- **Found on the way, all fixed:**
  - the first build took the newest packages (anthropic 2.9.0, langfuse 5.2.0): pinned with
    `requirements.lock` (choice 12);
  - `langchain` was missing: `langfuse.langchain` imports it; added to `pyproject.toml`;
  - `.env` values had quotes and a space after `=`: `load_dotenv()` strips them, but
    `docker run --env-file` (and `kubectl create secret --from-env-file`) keep them literally,
    so the keys and the Langfuse URL were broken inside the container ("Connection error",
    host `"https`). `.env` is now `NAME=value` with nothing around the value.
| 2026-11-18 | v3, `c1f42cd` (image `148b1db`) | DP-5 passed | Qdrant on the VM restored from the laptop's snapshot: 4313 points |

### 2026-11-18 details (the cluster, part 1)

- **VM:** Hetzner CPX22, Helsinki, `204.168.182.10`; k3s v1.37.2+k3s1; `kubectl get nodes` shows one node `Ready`.
- **Image:** `ghcr.io/amine789/neuro-rag-api:148b1db` pushed and public (an anonymous pull request got 200).
- **Secret:** `neuro-rag-keys` created from `.env` (7 entries).
- **Qdrant:** `qdrant-0` `1/1 Running`; snapshot `papers-8328499992741243-2026-11-18-16-24-54.snapshot`
  (28,075,008 bytes, sha256 `f73a77fe…a7f080`, matching Qdrant's checksum) uploaded through
  `kubectl port-forward svc/qdrant 6334:6333`.
- **DP-5:** `points_count` 4313.
- **Snags, for the record:** a new terminal without `KUBECONFIG` made kubectl try `localhost:8080`;
  a stopped port-forward made the first count fail with an empty answer (and `curl -s` hid the failed upload).
  Each step and its fix is in `docs/deploy-commands-explained.pdf`.
| 2026-11-18 | v3 (image `148b1db`) | live; DP-6 and DP-7 passed | `http://204.168.182.10/ask` answers from the internet |

### 2026-11-18 details (the cluster, part 2: live)

- **Step 5:** the image tag set in `api.yaml` (`148b1db`), then `kubectl apply -f deploy/k8s/`
  created the API Deployment and Service, the rate-limit Middleware and the Ingress (Qdrant unchanged).
- **DP-6:** `curl http://204.168.182.10/health` gave `{"status":"ok"}`; q01 on
  `http://204.168.182.10/ask` gave a 200 with three sentences cited `[1]`, PMC6226095 page 6.
- **DP-7:** from outside, `204.168.182.10:6333` and `:8000` don't answer (curl code 000); only port 80 is public.
- **DP-4:** `kubectl get pods`: `qdrant-0` and the `api-…` pod both `1/1 Running`.
- **DP-12:** the public q01 request left its trace in Langfuse (`ask` → `search`, `answer` → `ChatAnthropic`).
- **DP-11:** 20 fast `/health` calls from one IP: the first 5 got `200` (the burst), the rest `429`.
- **DP-9:** `kubectl delete pod qdrant-0` and `kubectl delete pod -l app=api`; both came back
  `1/1 Running`, `points_count` still 4313, q01 on the public URL still answered.
- **DP-8 (passed, after rewording):** `compare_search.py` through the port-forward
  (`eval/results/search_compare_2026-11-18.csv`) against 2026-11-04's:
  - dense, the mode the API and the eval use: 40 of 40 rows identical (same 5 chunks, same order);
    page@5 24 vs 24;
  - hybrid: same paper@5 and page@5 hits on all 40 rows (page@5 23 vs 23); 12 rows differ in the
    chunks themselves (neighbours swap places in 8, one chunk swapped in 4, e.g. q06's 3rd and 4th),
    likely near-ties in the rank fusion and Qdrant's approximate search after the restore, not proven.
  - The criterion first said every row's `chunk_ids`; reworded the same day (with approval) to
    "dense identical, hybrid hits unchanged", since hybrid is not used in production.
- **DP-13 prep:** `.github/workflows/ci.yml` written (free tests, pinned versions). IN-11 marked
  `integration`: it reads `data/tei/PMC6226095.tei.xml`, which is gitignored, so it would fail on
  GitHub's machine; it stays a laptop test.
- **DP-13:** the push of `0003986` started the `ci` workflow on GitHub Actions; the run was green
  (free tests passed, integration and llm deselected).
- **DP-10:** `eval/results/2026-11-18_2129_deployed/`: 50 runs, 0 failed, $0.26. Against the
  baseline: paper@5 0.89 = 0.89, page@5 0.67 = 0.67, cites expected 0.86 = 0.86, not covered
  1.00 = 1.00, correctness 0.68 vs 0.67, faithful 0.91 vs 0.97. Accepted 2026-11-18.

| 2026-11-18 | v3 (image `148b1db`) | DP-1 to DP-13 done; row 7 validated | live at `http://204.168.182.10` |
| 2026-12-07 | redeploy with the loop, in progress | reranker switched to `jinaai/jina-reranker-v1-tiny-en` in `config.py` and the Dockerfile (they must match) | free tests passed (user, `pytest -m "not integration and not llm"`); image `107b3c0` built and pushed to ghcr.io (2026-12-07); not deployed yet; live server still on image `1518ab4` (row 8), `/health` 200; user can ssh to the VM from the new laptop |
| 2026-12-07 | image `107b3c0` (loop + on-topic check + jina tiny) | **rolled out, live**; pod 1/1 Running, 0 restarts; `/health` 200 | by hand with curl: sourdough `declined`; Ythdf1 retrieve → grade:good → generate, 2 cited pages of PMC6226095; Parkinson's 3 weak searches, 2 rewrites, web, grade:weak, fallback, "papers don't cover" (no web answer). No warning in the pod's log, so no web, grader or rewrite call raised an error: the web pages were graded weak, or none were usable. Asked again with the eval's wording ("...cause the motor symptoms of Parkinson's disease?"): web → grade:good → generate, `used_web` true, 2 web sources (StatPearls NBK536995, PMC10842063). **All paths tried work on the server**; the web grade depends on the wording and the run |
| 2026-12-07 | CI, branch `ci-test` | a test broken on purpose (`tests/test_red.py`, `assert 1 == 2`) | the GitHub Actions run went **red**, as expected (user, Actions tab); the branch is deleted |
| 2026-12-07 | CD, `deploy/k8s/github-cd.yaml` | account `github-cd` created on the cluster; `kubectl auth can-i` as that account | patch `deployments/api` **yes**, patch `statefulsets/qdrant` **no**, get `secrets` **no** (user) |
| 2026-12-07 | CD, GitHub secrets | `KUBE_TOKEN` (the key of `github-cd`) and `KUBE_CA` (the cluster's certificate) added to the repo | both listed on GitHub (user); not used by a workflow yet |
| 2026-12-07 | CD, `deploy` job, first run | build and push the image from GitHub Actions | **failed at the push**: `permission_denied: write_package`; login and build worked. The repo needs the Write role on the `neuro-rag-api` package. Live server not touched |
| 2026-12-07 | CD, `deploy` job, re-run after the package permission | build and push from GitHub Actions | **green** (user); image `915def2` is on ghcr.io and can be pulled without a login (checked, 200). Not rolled out: live server still on `107b3c0` |
| 2026-12-07 | CD, first automatic rollout (image `9126e3b`) | a push to `main`: tests, build, push, rollout | **green** (user); checked on the cluster: Deployment `api` runs `9126e3b`, pod 1/1 Running, 0 restarts; `/health` ok. `/ask` not re-tested (no app code changed since `107b3c0`). Going back on a failed rollout: **not tested yet** |
| 2026-12-08 | CD, rollback test (image `0094092`, start command broken on purpose) | does a failed rollout go back by itself? | **the cluster went back**: the new pod crashed (2 restarts in 31 s), the old pod stayed 1/1, `/health` ok at each of 2 checks (during and after); 5 minutes after the rollout started the broken pod was deleted and the Deployment was on `9126e3b` again. The user first reported the run as green; expected red, to confirm. Repair (`git revert`) not pushed yet |
| 2026-12-08 | CD, repair after the rollback test (image `47781a8`) | `git revert` of the break, pushed | **green** (user); checked: Deployment `api` on `47781a8`, pod 1/1, 0 restarts, `/health` ok. The broken run is **red** on GitHub, as expected (user) |
| 2026-12-08 | CD, skip when the app did not change | a push with only `ci.yml`, README and docs changes | "Did the app change?" printed `changed=no` (user); the Deployment stayed on `47781a8`. **CI/CD done** |
| 2026-12-08 | live Qdrant, index check (telemetry, read-only) | is the HNSW index used? | **no**: 0 of 4313 dense vectors indexed, index type `plain` (the collection is below `indexing_threshold` 10000 KB), so dense search is an exact scan; 58 searches, 0.43 ms on average, 7 ms at most |
| 2026-12-08 | rate limit, per IP or shared? | Traefik's Service has `externalTrafficPolicy: Cluster` behind k3s's load balancer, which usually hides the visitors' IPs | **shared by everyone**: after the limit was used up from the Mac, a phone (asked to use mobile data) got `Too Many Requests` (user). Fix planned: `externalTrafficPolicy: Local` |
| 2026-12-08 | rate limit, after `deploy/k8s/traefik-config.yaml` (`externalTrafficPolicy: Local`) | the same test from the Mac and a phone | **per visitor now**: the phone got `{"status":"ok"}` (user) |
