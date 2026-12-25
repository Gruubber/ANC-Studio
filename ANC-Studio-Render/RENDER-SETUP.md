# ANC Studio on Render

Keep your current free Python web service at **https://anc-studio.onrender.com**. Add one free **Static Site** for the page you share. Updating the Python service alone still leaves visitors waiting on Render’s wake-up screen.

## 1. Update the existing project

1. Extract the ZIP. Open the GitHub repository already connected to your Render web service.
2. Place the extracted files in the same folder as the existing `main.py`. Replace the matching project files and include the entire `static` folder, especially `static/example`. Keep the folder structure. Commit to the deployed branch.
3. In the [Render Dashboard](https://dashboard.render.com/), open the existing **anc-studio** web service. Keep its working settings if they already point to the correct files. Make sure the latest commit deploys. If auto-deploy is off, choose **Manual Deploy → Deploy latest commit**.
4. Open [the health check](https://anc-studio.onrender.com/api/health). After the service starts you should see `"status":"online"`.

If you need to correct earlier path issues, set **Root Directory** to the folder containing both `main.py` and `requirements.txt`. Leave it blank if you see both on the first page of the repository. With this root selected, the Python build command is `pip install -r requirements.txt` and the start command is `python -m uvicorn main:app --host 0.0.0.0 --port $PORT`.

## 2. Add a free static site

In Render, select [New → Static Site](https://dashboard.render.com/static/new). Connect the same repository and branch. Choose **Static Site** so you keep just one Python service.

| Setting | Value |
| --- | --- |
| Name | `anc-studio-demo` or another available name |
| Root Directory | Same folder as `build_site.py`. Leave blank for the repository root. |
| Build Command | `python3 build_site.py` |
| Publish Directory | `dist` |
| Environment variable | `SKIP_INSTALL_DEPS` set to `true` |

The build already points to https://anc-studio.onrender.com. If you ever change the backend address, set `ANC_API_URL` on the static site to the new HTTPS origin and rebuild. This setting is public. Never put a secret or password in it.

Click **Deploy Static Site**. Copy the actual HTTPS address assigned by Render. The name may have a suffix. The included `render.yaml` is an optional alternative for Blueprint users creating the static site from the repository root. Use only one creation method.

## 3. Connect the two services

1. Return to the original **anc-studio web service** and open **Environment**.
2. Add the key `ANC_FRONTEND_ORIGIN`. Set its value to the **new static site address** that you just copied. Include `https://` and omit the final slash and any path. For example, if Render gave you `https://anc-studio-demo-123.onrender.com`, paste that whole address. Use your actual address.
3. Save and deploy the web service. Leave the original service running on its free plan.

## 4. Confirm the link before submitting

Open the **new static site link** in a private browser window. The initial example shows 15.87 dB for LMS and 15.30 dB for NLMS. Play Noisy and LMS. Check that you can open the Spectrogram tab. This part works even if the Python service is asleep.

Select **Pink**, keep the other defaults, and click **Run experiment**. Once the server wakes up, the scores should change to 7.90 dB and 8.91 dB. If the page keeps showing “Demo only”, check the exact address in step 3 and confirm the original service has deployed the updated `main.py`.

**Share the new static site address with the instructor** and put it in section 10.3 of the report. The original web service address still works as a backup, but may display Render’s wake-up screen.

## What runs where

The first page uses saved results for the six-second example. The graphs load separately and playback requests WAV files as needed. The page checks the server in the background, with limited retries during startup. There is no continuous keep-alive. New runs use Python for both filters. The browser sends recordings only when you click Run experiment. The saved demo contains only the bundled example.

For local use, run `python run.py` as before. No second local server or Render settings are needed. If you change the default recording, algorithms or settings, run `python prepare_demo.py` from the project folder and commit the refreshed `static/example` files.

[Render static site documentation](https://render.com/docs/static-sites) and [free service limits](https://render.com/docs/free)
