"""Run: python3 -m unittest discover home/.local/share/agent-run"""
import subprocess
import tempfile
import unittest
from pathlib import Path

from approval import risk

RISKY = r"""
wrangler deploy
npx -y wrangler@latest deploy --env production
cd app && npm run deploy
CI=1 pnpm deploy:prod
yarn migrate
make deploy
./scripts/deploy.sh prod
bash scripts/migrate-db.sh
bash -c "cd x; vercel --prod"
vercel
terraform apply -auto-approve
terraform -chdir=infra destroy
kubectl -n prod delete pod x
helm upgrade web ./chart
npx prisma migrate deploy
prisma db push
python manage.py migrate
docker compose exec web python manage.py migrate
uv run alembic upgrade head
supabase db push
wrangler d1 migrations apply DB --remote
psql "$URL" -c "DROP TABLE users"
ssh box 'cd app && ./deploy.sh'
echo "$(fly deploy)"
npm publish
gh release create v1
wrangler secret put KEY
aws s3 rm s3://bucket --recursive
gcloud run services delete web
sudo rm x
rm -rf ~
agent-run approve t5 abc
git push origin main
git push -u origin HEAD:main
git push --force origin +feature:refs/heads/master
git push origin --delete main
git push --all
git push origin "$BRANCH"
git checkout main && git merge feature && git push
gh pr merge 12 --squash
"""
FINE = r"""
git push --force origin feature
git push --tags
git reset --hard HEAD~1
git push origin --delete old-branch
gh pr create --fill
git clean -fd
rm -rf node_modules dist
rm -rf ./build
npm install
npm test
npm run build
npm run dev
npm run build:release
cargo build --release
grep -rn deploy src
git commit -m "deploy: run wrangler deploy"
cat scripts/deploy.sh
rg "npm run deploy"
echo "npm run deploy"
npx vitest run deploy.test.ts
wrangler dev
wrangler deploy --dry-run
wrangler d1 execute DB --local --command "select 1"
terraform plan
kubectl get pods
npx prisma generate
prisma migrate status
npm run migration:generate
psql -c "select * from users"
gh pr create --title "Deploy fix"
docker build -t x .
python train.py
node tests/migrate.test.js
agent-run pi-vibe "fix the deploy script"
curl https://example.com
"""


class Risk(unittest.TestCase):
    def test_risky(self):
        for command in RISKY.strip().splitlines():
            with self.subTest(command):
                self.assertIsNotNone(risk(command))

    def test_fine(self):
        for command in FINE.strip().splitlines():
            with self.subTest(command):
                self.assertIsNone(risk(command))

    def test_text_written_to_a_file_is_not_run(self):
        self.assertIsNone(risk("cat > README.md <<'EOF'\nnpm run deploy\nEOF\ngit add ."))
        self.assertIsNotNone(risk("cat > README.md <<'EOF'\nhi\nEOF\nnpm run deploy"))
        self.assertIsNotNone(risk("bash <<'EOF'\nnpm run deploy\nEOF"))


class Push(unittest.TestCase):
    """A push that names no branch depends on where it runs."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        git = lambda *args: subprocess.run(["git", "-C", self.root, *args], check=True, capture_output=True)
        git("init", "-q", "-b", "main", "repo")
        git("init", "-q", "--bare", "remote.git")
        git = lambda *args: subprocess.run(["git", "-C", self.root / "repo", *args], check=True, capture_output=True)
        git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "one")
        git("remote", "add", "origin", "../remote.git")
        git("push", "-q", "-u", "origin", "main")
        git("worktree", "add", "-q", "-b", "feature", "../tree")
        git("worktree", "add", "-q", "--track", "-b", "tracks-main", "../tracking", "origin/main")

    def test_on_main(self):
        for command in ("git push", "git push origin", "git push origin HEAD", 'git push origin "$(git branch --show-current)"', "git push --force"):
            with self.subTest(command):
                self.assertEqual(risk(command, self.root / "repo"), "pushes to main")
                self.assertIsNone(risk(command, self.root / "tree"))

    def test_follows_folder_and_branch(self):
        tree, repo = self.root / "tree", self.root / "repo"
        self.assertIsNotNone(risk(f"cd {repo} && git push", tree))
        self.assertIsNotNone(risk(f"git -C {repo} push", tree))
        self.assertIsNone(risk(f"cd {tree} && git push", repo))
        self.assertIsNone(risk("git checkout -b fix && git push -u origin fix", repo))
        self.assertIsNone(risk("git switch -c fix && git push", repo))

    def test_branch_that_pushes_to_main(self):
        tracking = self.root / "tracking"
        subprocess.run(["git", "-C", tracking, "config", "push.default", "upstream"], check=True)
        self.assertIsNotNone(risk("git push", tracking))


if __name__ == "__main__":
    unittest.main()
