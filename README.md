# ClassPulse AI

Team 3 developed ClassPulse for MASY1-GC1800 Emerging Technologies at NYU SPS. The prototype turns voluntary student reflections into source-linked learning signals and topic summaries for instructor review. The October 2026 demonstration used fictional data on one Mac. Independent classification accuracy and faculty time savings remain unmeasured.

## Try the classroom demo

Open the [classroom demo file](demo/classpulse-classroom.html) on GitHub, choose **Download raw file**, then open the downloaded HTML in Chrome. It runs offline and needs no installation or API key.

Each time the page opens, it generates nine fictional reflections from templates. Select **Open ClassPulse** to review the current class and follow a source back to the original comment. Select **Generate new class** for another set, or **Use midterm case** to explore the nine recorded reflections and the saved Qwen draft from October 25.

## Run the prototype

Use a local folder outside Desktop, Documents, and Downloads on macOS. With Python 3.12, create a project environment and install the existing dependencies:

```sh
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Follow the [Chrome extension setup](extension/INSTALL.md) to register the Python native host and load the unpacked extension. For local generation, start Ollama and make the configured model `qwen3.5:35b-mlx` available locally. The first use of the separate text-masking model requires a download. The extension calls Ollama on the same machine. The Streamlit interface can be opened with `.venv/bin/streamlit run classpulse_app.py`; the extension is the interface used in the local model demonstration.

## Project materials

- [Chrome extension](extension/) and [Python service](classpulse/service.py)
- [Analysis and review prompts](classpulse/prompts/)
- [Draft course topics and learning objectives](data/classpulse/course_context.json)
- [Fictional dataset](data/classpulse/reflections_v1.json) and [reserved split](data/classpulse/split_v1.json)
- [Independent labeling guide](review/LABELING_GUIDE.md)

Topic summaries require five eligible reflections. This counts submissions and does not guarantee anonymity. A reviewer can exclude individual records and reject a draft summary. Use fictional inputs for the local demonstration. The prototype has no shared classroom authentication or institutional deployment.
