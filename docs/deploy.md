# Deploy TradeMind

The live URL is **PENDING – owner deploys on Render**.

## Deploy on Render

1. Sign in to the [Render Dashboard](https://dashboard.render.com/) and choose **New → Blueprint**.
2. Find `codewithmmui/TradeMind` and click **Connect**. Connect your GitHub account and grant Render access to the repository if prompted.
3. Name the Blueprint `trademind`, select the `main` branch, and keep `render.yaml` as the Blueprint path.
4. Confirm the proposed `trademind` web service uses the **Free** plan. If you want OpenAI-assisted reports, enter `OPENAI_API_KEY` in the Blueprint form. A blank key uses template reports. Click **Deploy Blueprint**. [Render Blueprint setup](https://render.com/docs/infrastructure-as-code#setup)
5. Wait for the service to go live. Open the service URL and check that the dashboard shows 300 closed synthetic trades and the temporary-upload notice. Append `/healthz` to the URL and check for `{"status":"ok"}`.
6. In the GitHub repository, open **Settings → Secrets and variables → Actions → Variables**. Add a repository variable called `LIVE_URL` with the service's base URL. The daily workflow appends `/healthz`.

To add or rotate the key later, open the Render service, choose **Environment**, set `OPENAI_API_KEY`, then save and deploy the change. The Blueprint's `sync: false` setting keeps the value out of the repository. Keep the key blank or remove it to use the built-in coach. [Render environment variables](https://render.com/docs/configure-environment-variables)

The Docker image runs as a non-root user with one Uvicorn worker for the 512 MB instance. It listens on Render's `PORT` and disables per-request access logging. Startup seeds the shared preview when the SQLite database is empty. The Free service's filesystem is temporary and uploaded trades can disappear on spin-down, restart, or redeploy. Use the public demo with synthetic data. [Render free service limits](https://render.com/docs/free)

## Run the release image locally

Run this from any directory with Docker running. Docker pulls the versioned Linux image and creates a named volume for your local journal. The platform flag also lets Docker Desktop run the image on Apple silicon using emulation.

```sh
docker run --rm --platform linux/amd64 -p 127.0.0.1:8000:8000 --mount type=volume,source=trademind-data,target=/data ghcr.io/codewithmmui/trademind:v1.0.0
```

Open http://127.0.0.1:8000/ to use the demo. Template coaching works without credentials. The named volume keeps your journal when you stop and recreate the container. [GitHub Release](https://github.com/codewithmmui/TradeMind/releases/tag/v1.0.0) · [GHCR package](https://github.com/users/codewithmmui/packages/container/package/trademind)

## Publish a release

Push a version tag matching a heading in the root [changelog](../CHANGELOG.md) from a commit on `main`. The Release workflow builds and tests the image before pushing it to GHCR, then publishes the matching changelog section as the GitHub Release notes.

Maintainers can also use **Actions → Release → Run workflow** on `main` and enter the same version tag. This creates the tag for the selected `main` commit and publishes it in the same run.

For a release without Actions dashboard access, push a commit to `main` with the exact subject `release: vMAJOR.MINOR.PATCH` and a matching changelog heading. The workflow creates the tag for that commit and publishes it in the same run.

For the first publish, open the package's **Package settings**, choose **Change visibility → Public**, and verify that Docker can pull it without signing in. GitHub starts new GHCR packages as private. [GitHub package visibility](https://docs.github.com/en/packages/learn-github-packages/configuring-a-packages-access-control-and-visibility)
