# How the pictures and the video are made

Everything in `docs/images` and `docs/video` comes from this folder. The screens are the real app (`app/src`) and the real setup questions (`src/agent_ops/wizard.py`), running on invented data. Contoso, its people, its agents and every number are made up.

| File | What it does |
|---|---|
| `client.ts` | The invented data. It takes the place of `app/src/client.ts`, so nothing talks to Fabric |
| `vite.config.mjs` | Serves the app with that data at http://localhost:5198 |
| `setup_transcript.py` | Runs the guided setup against a pretend tenant and records what it prints |
| `shots.py` | Takes the app screenshots |
| `states.py` | Takes the app pictures the video moves between |
| `stage.html` | The scenes of the video, the banner and the diagram |
| `render.py` | Draws the stills, the video and the short preview |

To make them again after a change to the app, you need Google Chrome, ffmpeg, [uv](https://docs.astral.sh/uv/), the app's packages (`npm ci` in `app`) and the project installed for development:

```
cd app
npx vite --config ../docs/media-source/vite.config.mjs
```

Leave that running. In a second terminal, in this folder, with the project's environment active:

```
uv run --no-project --with playwright python shots.py
uv run --no-project --with playwright python states.py
python setup_transcript.py > build/setup.json
uv run --no-project --with playwright python render.py
uv run --no-project --with playwright python render.py video
```

`render.py check 3 48` draws single frames at those seconds into `build/`, which is quicker than the whole video. The first command above is also a way to try the app without a Fabric workspace.
