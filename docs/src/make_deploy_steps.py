"""Builds docs/deploy_steps.pdf: the redeploy with the loop, command by command (needs reportlab).

    python docs/src/make_deploy_steps.py docs/deploy_steps.pdf

Each command is one step(...) call: add the next ones, and change a status from NEXT to DONE, as the
redeploy goes on. The first deployment (2026-11) is in docs/deploy-commands-explained.pdf.
"""
import sys
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import KeepTogether, Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle

ss = getSampleStyleSheet()
H1 = ParagraphStyle("H1", parent=ss["Heading1"], fontSize=20, leading=24, spaceAfter=8)
H2 = ParagraphStyle("H2", parent=ss["Heading2"], fontSize=14, spaceBefore=14, textColor=colors.HexColor("#1d4ed8"))
H3 = ParagraphStyle("H3", parent=ss["Heading3"], fontSize=11.5, spaceBefore=8, spaceAfter=4)
B = ParagraphStyle("B", parent=ss["BodyText"], fontSize=10, leading=14)
CELL = ParagraphStyle("cell", parent=B, fontSize=9, leading=12)
PART = ParagraphStyle("part", parent=CELL, fontName="Courier-Bold", fontSize=8.5)
CODE = ParagraphStyle("code", fontName="Courier-Bold", fontSize=8.6, leading=11.5)
GREY = colors.HexColor("#9ca3af")
story, number = [], 0


def boxed(text):
    """A shaded box of preformatted text (a command or a drawing)."""
    t = Table([[Preformatted(text.strip("\n"), CODE)]], colWidths=[17 * cm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#eef2f7")), ("BOX", (0, 0), (-1, -1), 0.6, GREY)]))
    return t


def step(title, status, where, command, what, parts=(), check="", happened=""):
    """One numbered step: title and status (DONE / NEXT), where it runs, the command, its explanation,
    a table of (part, meaning) pairs, how to check it, and what happened for us (optional)."""
    global number
    number += 1
    color = "#15803d" if status == "DONE" else "#b45309"
    block = [Paragraph(f'Step {number}. {title} <font color="{color}">[{status}]</font>', H3),
             Paragraph(f"<b>Runs on:</b> {where}", CELL), Spacer(1, 3), boxed(command), Spacer(1, 4),
             Paragraph(f"<b>What it does.</b> {what}", B)]
    if parts:
        t = Table([[Paragraph(escape(a), PART), Paragraph(b, CELL)] for a, b in parts], colWidths=[5.6 * cm, 11.4 * cm])
        t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, GREY), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        block += [Spacer(1, 3), t]
    if check:
        block.append(Paragraph(f"<b>How to check it worked.</b> {check}", B))
    if happened:
        block.append(Paragraph(f"<b>What happened for us.</b> {happened}", B))
    story.append(KeepTogether(block + [Spacer(1, 8)]))


def section(title, text=""):
    """A heading, with an optional paragraph under it."""
    story.append(Paragraph(title, H2))
    if text:
        story.append(Paragraph(text, B))


story.append(Paragraph("Redeploying Neuro-RAG with the corrective loop", H1))
story.append(Paragraph("Every command, in order, and what it means. Started 2026-12-07. DONE = already run; "
                       "NEXT = still to run. The first deployment is in deploy-commands-explained.pdf.", B))
section("The big picture", "The image is not sent to the VM directly. The Mac uploads it to GitHub's registry, "
        "and the VM downloads it from there. The API keys travel separately, as a Kubernetes Secret.")
story += [Spacer(1, 4), boxed("""
 your Mac  --build + push-->  ghcr.io (GitHub)  <--pull--  VM 204.168.182.10 (k3s)
 your Mac  --------------- keys from .env, as a Secret -------------->  VM"""), Spacer(1, 4),
          Paragraph("<b>What changes on the server:</b> image 1518ab4 (search + MiniLM reranker) becomes 107b3c0 "
                    "(on-topic check, corrective loop, jina tiny reranker).", B)]

section("1. Check and save the code")
step("Check the VM is reachable", "DONE", "the VM, from the Mac",
     'ssh root@204.168.182.10 "kubectl get pods"',
     "Logs into the VM and lists what runs in the cluster. Everything later depends on this access.",
     [("ssh root@204.168.182.10", "open a secure connection to the VM as its administrator"),
      ('"kubectl get pods"', "the command to run there: list the running containers (pods)")],
     happened="Login works from the new laptop.")
step("Run the free tests", "DONE", "the Mac", 'pytest -m "not integration and not llm" -v',
     "Runs the tests that need no database and no paid API, before anything is built.",
     [('-m "not integration and not llm"', "skip the tests that need Qdrant or call Claude"), ("-v", "one line per test")],
     happened="Passed, after switching the reranker to jina tiny in config.py and the Dockerfile.")
step("Load the SSH key, then push the commit", "DONE", "the Mac, to GitHub",
     "ssh-add --apple-use-keychain ~/.ssh/id_ed25519\ngit push origin main",
     "Unlocks the SSH key so git can prove who you are, then uploads the commit the image is named after.",
     [("ssh-add", "load a key into the agent, the program that holds unlocked keys"),
      ("--apple-use-keychain", "save the passphrase in the Mac's keychain"),
      ("git push origin main", "send the main branch to GitHub")],
     happened='The first push failed with "Permission denied (publickey)": no key was loaded.')

section("2. Put the image on GitHub")
step("Log Docker in to GitHub's registry", "DONE", "the Mac, to GitHub",
     "pbpaste | docker login ghcr.io -u amine789 --password-stdin",
     "Lets Docker upload images to your account. First create a classic token at github.com/settings/tokens with "
     "write:packages, and copy it. Never put it in chat or in git.",
     [("pbpaste |", "send the clipboard (the token) into the next command, so it is never typed or shown"),
      ("docker login ghcr.io", "log in to GitHub's registry, not Docker Hub"),
      ("--password-stdin", "read the password from the pipe")], check='It prints "Login Succeeded".',
     happened='Two tries answered "denied: denied" before the login succeeded. The registry needs a classic token '
              "(ghp_...); the account password and fine-grained tokens don't work.")
step("Build the image and upload it", "DONE", "the Mac, to GitHub",
     "docker buildx build --platform linux/amd64 \\\n    -t ghcr.io/amine789/neuro-rag-api:107b3c0 --push .",
     "Follows the Dockerfile: installs Python packages, copies the code, downloads the three models, then uploads "
     "the result. The live server is not touched.",
     [("docker buildx build", "build an image, able to target another type of processor"),
      ("--platform linux/amd64", "the VM's type (Linux on Intel/AMD), whatever the Mac has"),
      ("-t ghcr.io/amine789/...:107b3c0", "the name: registry, account, image, and the git commit as its tag"),
      ("--push", "upload it when the build ends"), (".", "build from this folder (run it at the repo root)")],
     check='The last lines say "pushing manifest for ghcr.io/amine789/neuro-rag-api:107b3c0", with no error.',
     happened="The first try left out the final dot: \"requires 1 argument\". With the dot, it built and pushed.")

section("3. Connect kubectl on this laptop", "The new laptop has no ~/.kube folder, so kubectl doesn't know the cluster yet.")
step("Copy the cluster's access file", "DONE", "the VM, to the Mac",
     "mkdir -p ~/.kube\nscp root@204.168.182.10:/etc/rancher/k3s/k3s.yaml ~/.kube/neuro-rag.yaml\n"
     "sed -i '' 's/127.0.0.1/204.168.182.10/' ~/.kube/neuro-rag.yaml\nchmod 600 ~/.kube/neuro-rag.yaml\n"
     "export KUBECONFIG=~/.kube/neuro-rag.yaml\nkubectl get nodes",
     "Gives the Mac remote control of the cluster. The file is an admin key: keep it out of git and chat.",
     [("mkdir -p", "create the folder if it isn't there"), ("scp", "copy a file between machines over SSH"),
      ("sed -i '' 's/A/B/'", "replace A with B in the file: 127.0.0.1 means \"this machine\", so it becomes the VM's IP"),
      ("chmod 600", "only your user can read the file"),
      ("export KUBECONFIG=...", "tell kubectl which file to use; repeat it in every new terminal"),
      ("kubectl get nodes", "ask the cluster for its machines")], check="One node, with status Ready.", happened="One node, Ready.")

section("4. Update the keys and roll out")
step("Update the Secret from .env", "DONE", "the cluster, from the Mac",
     "kubectl create secret generic neuro-rag-keys --from-env-file=.env \\\n"
     "    --dry-run=client -o yaml | kubectl apply -f -",
     "Replaces the keys stored in the cluster. The loop needs OPENROUTER_API_KEY and FIRECRAWL_API_KEY, and the "
     "Langfuse keys changed with the new account.",
     [("--from-env-file=.env", "one entry per NAME=value line; quotes and spaces are kept literally, so .env must have none"),
      ("--dry-run=client -o yaml", "only write the Secret as text, don't create it (it already exists)"),
      ("| kubectl apply -f -", "send that text to the cluster, which updates the existing Secret")],
     check='It prints "secret/neuro-rag-keys configured". A warning about a missing annotation is harmless.',
     happened="It printed configured.")
step("Switch the server to the new image", "DONE", "the cluster, from the Mac",
     "sed -i '' 's/neuro-rag-api:1518ab4/neuro-rag-api:107b3c0/' deploy/k8s/api.yaml\n"
     "kubectl apply -f deploy/k8s/api.yaml\nkubectl rollout status deployment/api",
     "Tells k3s which image to run. It downloads it and starts a new pod, which also reads the new keys.",
     [("sed -i '' 's/OLD/NEW/'", "write the new image tag in api.yaml"),
      ("kubectl apply -f FILE", "make the cluster match the file"),
      ("rollout status deployment/api", "wait, and report when the new pod is ready")],
     check='It ends with "successfully rolled out".', happened="Successfully rolled out (2026-12-07).")
step("Test the live server", "DONE", "the VM, from the Mac",
     "curl http://204.168.182.10/health\ncurl -X POST http://204.168.182.10/ask \\\n"
     "    -H \"Content-Type: application/json\" \\\n    -d '{\"question\": \"best sourdough recipe\"}'",
     "Checks the server answers and runs the new code. Then ask a covered question and the Parkinson's one.",
     [("-X POST", "send data instead of only reading a page"), ("-H", "a header: the data is JSON"), ("-d", "the data: the question")],
     check='Health answers ok, and sourdough returns "path": ["declined"], which the old version cannot do.',
     happened="Sourdough was declined and Ythdf1 was answered with citations. Parkinson's reached the web, but the result was "
              "graded weak and it ended in the fallback. The log (kubectl logs deployment/api) showed no error. "
              "Asked again with the eval's wording, it answered from 2 web pages (used_web true).")

section("5. CI and CD with GitHub Actions", "CI runs the free tests on every push. On main, CD then builds the image and rolls it out.")
step("Check that CI catches a broken test", "DONE", "the Mac, to GitHub",
     "git switch -c ci-test\necho 'def test_red(): assert 1 == 2' > tests/test_red.py\ngit add tests/test_red.py\n"
     'git commit -m "Break CI on purpose"\ngit push -u origin ci-test',
     "Pushes a test that always fails, on its own branch, so main stays clean.",
     [("git switch -c ci-test", "create a branch and move to it"),
      ("echo '...' > FILE", "write that line into a new file"),
      ("git push -u origin ci-test", "upload the branch; the push starts the workflow in .github/workflows/ci.yml")],
     check="In the Actions tab on GitHub, the run is red.", happened="It went red (2026-12-07).")
step("Delete the test branch", "DONE", "the Mac and GitHub",
     "git switch main\ngit branch -D ci-test\ngit push origin --delete ci-test",
     "Removes the broken test together with its branch.",
     [("git switch main", "go back to main; test_red.py disappears from the folder"),
      ("git branch -D", "delete the branch on the Mac, even though it was never merged"),
      ("git push origin --delete", "delete it on GitHub")],
     check="git branch shows only the branches you want to keep.", happened="Only main is left on the Mac.")

step("Create GitHub's account on the cluster", "DONE", "the cluster, from the Mac",
     "export KUBECONFIG=~/.kube/neuro-rag.yaml\nkubectl apply -f deploy/k8s/github-cd.yaml\n"
     "kubectl auth can-i patch deployments/api --as=system:serviceaccount:default:github-cd\n"
     "kubectl auth can-i patch statefulsets/qdrant --as=system:serviceaccount:default:github-cd\n"
     "kubectl auth can-i get secrets --as=system:serviceaccount:default:github-cd",
     "Creates an account that can only update the API, then checks its limits. GitHub will use it instead of the admin key.",
     [("kubectl apply -f FILE", "create the account, its Role, the link between them, and the Secret holding its key"),
      ("kubectl auth can-i ACTION", "ask the cluster whether something is allowed; nothing is changed"),
      ("--as=system:serviceaccount:default:github-cd", "ask as GitHub's account (in the default namespace), not as admin")],
     check="Four lines say created, then: yes, no, no.", happened="yes, no, no (2026-12-07).")

step("Give the account's key to GitHub", "DONE", "the cluster, to GitHub",
     "kubectl get secret github-cd-token -o jsonpath='{.data.token}' | base64 -d | pbcopy\n"
     "# paste it on GitHub as the secret KUBE_TOKEN, then:\n"
     "kubectl get secret github-cd-token -o jsonpath='{.data.ca\\.crt}' | base64 -d | pbcopy\n"
     "# paste it on GitHub as the secret KUBE_CA, then:\npbcopy < /dev/null",
     "Copies the key, then the cluster's certificate, to the clipboard without showing them. On GitHub: the repo's Settings, "
     "Secrets and variables, Actions, New repository secret. Never put the key in chat or in git.",
     [("-o jsonpath='{.data.token}'", "print only that field of the Secret"),
      ("base64 -d", "Kubernetes stores Secret values encoded in base64; this decodes them"),
      ("| pbcopy", "send the result to the clipboard instead of the screen"),
      ("KUBE_CA", "the cluster's certificate (not secret): lets GitHub check it is talking to your server"),
      ("Name box / Secret box", "the Name box gets only KUBE_TOKEN (no = sign); the Secret box gets only the pasted text"),
      ("BEGIN / END CERTIFICATE", "both lines are part of the certificate: keep them"),
      ("which key this is", "the password of the cluster account github-cd, made by k3s; not one of the API keys in .env"),
      ("pbcopy < /dev/null", "empty the clipboard")],
     check="GitHub lists two repository secrets: KUBE_CA and KUBE_TOKEN. Their values can't be read back.",
     happened="Both secrets are listed (2026-12-07).")
step("Let the repo's workflow upload images", "DONE", "GitHub, in the browser",
     "github.com/users/amine789/packages/container/neuro-rag-api/settings\n"
     "Manage Actions access > Add Repository > NEURO-RAG-ASSISANT > role: Write",
     "The image was first uploaded from the Mac with a personal token, so the package may not accept uploads from "
     "the repo's workflow. This allows them.",
     [("Manage Actions access", "which repos' workflows may use this package"), ("Write", "may upload new images; Read is not enough")],
     check="The repo is listed with the role Write. If a run already failed, open it and choose Re-run failed jobs.",
     happened="The first run's upload failed with \"permission_denied: write_package\": the login and the build worked, "
              "but the repo had no Write role on the package. Manage access (people) is a different box and doesn't help. "
              "With the repo added, the same run passed.")

step("GitHub builds and uploads the image", "DONE", "the Mac, to GitHub",
     'git add .github/workflows/ci.yml deploy/k8s/github-cd.yaml docs\n'
     'git commit -m "CD: build and push the image after the tests"\ngit push',
     "Adds the deploy job to ci.yml. After the tests pass on main, GitHub's machine builds the image and uploads it, "
     "tagged with the commit. The live server is not touched yet.",
     [("needs: free-tests", "in ci.yml: run only if the tests passed"),
      ("if: ... refs/heads/main", "in ci.yml: only for pushes to main"),
      ("GITHUB_TOKEN", "a temporary token GitHub makes for each run; replaces the personal token"),
      ("${GITHUB_SHA::7}", "the first 7 characters of the commit, used as the image's tag")],
     check="In the Actions tab, free-tests and deploy are both green, and the package shows a new tag.",
     happened="git push was rejected (fetch first): ci.yml had also been edited on the GitHub website. The fix is "
              "git pull --no-rebase --no-edit -X theirs (merge, keeping GitHub's version where they conflict), then git push. "
              "After the package permission, deploy went green: image 915def2 is on ghcr.io.")

step("GitHub rolls the image out", "DONE", "GitHub's machine, to the cluster",
     'echo "$KUBE_CA" > ca.crt\n'
     'K="kubectl --server=https://204.168.182.10:6443 --certificate-authority=ca.crt --token=$KUBE_TOKEN"\n'
     "$K set image deployment/api api=$IMAGE:${GITHUB_SHA::7}\n"
     "$K rollout status deployment/api --timeout=5m || { $K rollout undo deployment/api; exit 1; }",
     "The last step of the deploy job in ci.yml. It runs by itself after each successful build; you only git push.",
     [("--server, --certificate-authority, --token", "where the cluster is, how to recognise it, and the github-cd key"),
      ("set image deployment/api api=...", "in the Deployment api, give the container api this image"),
      ("rollout status --timeout=5m", "wait up to 5 minutes for the new pod to be ready"),
      ("|| { ... undo; exit 1; }", "if it isn't ready: go back to the old version and mark the run red")],
     check='The step prints "successfully rolled out", and kubectl get deployment api -o wide shows the new tag.',
     happened="Green on the first try (2026-12-07). The server runs 9126e3b, 1/1 ready, and /health answers ok. "
              "The undo part has not been tried yet. Note: api.yaml in git still says 107b3c0, so applying that file by "
              "hand would bring the old version back.")

step("Test the automatic rollback", "DONE", "the Mac, to GitHub, to the cluster",
     "sed -i '' 's/app:create_app\"/app:broken\"/' Dockerfile\n"
     'git commit Dockerfile -m "Break the server on purpose (rollback test)"\ngit push\n'
     "# while deploy runs:\nkubectl get pods -w\ncurl http://204.168.182.10/health\n"
     "# after the run is red:\nkubectl get deployment api -o wide\ngit revert --no-edit HEAD\ngit push",
     "Makes the image start a function that doesn't exist. The tests don't start the container, so they pass, but the new "
     "pod crashes. k3s keeps the old pod until a new one is ready, so the site should stay up.",
     [("sed ... Dockerfile", "replace create_app with broken in the start command"),
      ("git commit Dockerfile", "commit only that file"), ("kubectl get pods -w", "show the pods live; Ctrl+C to stop"),
      ("git revert --no-edit HEAD", "a new commit that undoes the last one; pushing it deploys a working image")],
     check="The new pod shows Error or CrashLoopBackOff, /health keeps answering ok, the run goes red after about 5 minutes "
           "with \"rolled back\", and the Deployment shows the previous tag again.",
     happened="The broken pod (0094092) kept crashing, and /health answered ok each time it was tried. After 5 minutes the "
              "Deployment went back to 9126e3b and the broken pod was deleted (2026-12-08). The repair push went "
              "green, and 47781a8 is live. The broken run is red on GitHub, as it should be.")

step("Skip the deploy when only docs change", "DONE", "the Mac, to GitHub",
     'git add .github/workflows/ci.yml README.md docs\ngit commit -m "CD: skip the deploy when the app did not change"\ngit push',
     "Adds a step to the deploy job that compares this push with the previous one. If no app file changed, the login, "
     "build and rollout steps are skipped and the server is left alone.",
     [("git diff --quiet A B -- FILES", "in ci.yml: did these files change between A and B? Prints nothing, only answers"),
      ("src Dockerfile requirements.lock pyproject.toml", "the files the image is made from"),
      ("github.event.before", "the commit main was on before this push"),
      ("$GITHUB_OUTPUT", "where a step writes a result for later steps to read"),
      ("if: ... == 'yes'", "on the last three steps: run only if the app changed")],
     check="The run is green, its Did the app change? step prints changed=no, and the three steps after it are skipped. If an "
           "app deploy fails for an outside reason, use Re-run failed jobs: a later docs push won't retry it.",
     happened="The step printed changed=no (2026-12-08), and the server stayed on 47781a8.")

section("6. Make the rate limit count each visitor", "k3s hid the visitors' IPs from Traefik, so everyone shared the same 10 requests a minute.")
step("See that the limit is shared", "DONE", "the Mac and a phone on mobile data",
     'for i in {1..15}; do curl -s -o /dev/null -w "%{http_code}\\n" http://204.168.182.10/health; done\n'
     "# at once, on the phone: http://204.168.182.10/health",
     "Uses up the limit from one network, then tries from another.",
     [("for i in {1..15}; do ...; done", "repeat the command 15 times"), ("-o /dev/null", "throw the page away"),
      ('-w "%{http_code}"', "print only the status: 200 is ok, 429 is too many requests")],
     check="If the phone gets an answer, the limit is per visitor. If it is refused too, the limit is shared.",
     happened="The phone got Too Many Requests: shared (2026-12-08).")
step("Keep the visitors' real IPs", "DONE", "the cluster, from the Mac",
     "kubectl apply -f deploy/k8s/traefik-config.yaml\n"
     "kubectl get svc traefik -n kube-system -o jsonpath='{.spec.externalTrafficPolicy}'",
     "Sets externalTrafficPolicy to Local, so Traefik sees each visitor's own IP. k3s updates Traefik by itself.",
     [("HelmChartConfig", "in the file: changes the settings of the Traefik built into k3s"),
      ("-n kube-system", "the namespace where k3s keeps its own services"),
      ("externalTrafficPolicy: Local", "hand the request over without replacing the sender's IP")],
     check="After up to a minute the second command prints Local. Then repeat the phone test: the phone should get ok. "
           "To undo: kubectl delete -f deploy/k8s/traefik-config.yaml",
     happened="The phone test was repeated and the phone got ok (2026-12-08).")

section("If something breaks: go back")
step("Return to the previous version", "ONLY IF NEEDED", "the cluster, from the Mac",
     "kubectl logs deployment/api --tail=50\nkubectl rollout undo deployment/api",
     "Shows the last 50 log lines to find the error, then restarts the previous image (1518ab4), which is still "
     "stored on GitHub. The Secret keeps its new keys.")


def footer(canvas, doc):
    canvas.setFont("Helvetica", 8)
    canvas.drawRightString(A4[0] - 2 * cm, 1.1 * cm, f"Neuro-RAG: deploy steps, page {doc.page}")


SimpleDocTemplate(sys.argv[1], pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm, bottomMargin=1.8 * cm,
                  title="Neuro-RAG: deploy steps").build(story, onFirstPage=footer, onLaterPages=footer)
print("wrote", sys.argv[1])
