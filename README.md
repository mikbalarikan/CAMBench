# CAMBench Open

**Can an AI agent turn a STEP model into verified machining operations?**

[Explore the gallery](https://huggingface.co/spaces/mikbalarikan/cambench-open) · [Get the dataset](https://huggingface.co/datasets/mikbalarikan/cambench-inputs) · [Download ZIP](https://huggingface.co/datasets/mikbalarikan/cambench-inputs/resolve/main/CAMBench-Open-v0.3.zip?download=true) · [Run protocol](PROTOCOL.md) · [Türkçe](#türkçe)

[![CAM-045, a ribbed robot link from the NavBotHub D1 project](https://huggingface.co/spaces/mikbalarikan/cambench-open/resolve/main/space/assets/CAM-045.webp)](https://huggingface.co/spaces/mikbalarikan/cambench-open)

CAMBench Open is a companion to [ReCADBench Open](https://huggingface.co/spaces/mikbalarikan/recadbench-open). ReCADBench starts with a scan. Here the agent receives the finished part and its stock, then creates toolpaths in a CAM system.

**[CAMBench Open v0.3.0](https://mikbalarikan-cambench-open.hf.space/#runs)** replays fixed-axis toolpaths, validates submissions and returns private reports. Sign in with Hugging Face to enter the leaderboard. Scores average the selected suite. Core 10 and experimental Extended 50 each have autonomous and assisted rankings. Missing tasks receive zero. The original v0.1 input archive remains unchanged.

[Compare two motion ZIPs locally in 3D](https://mikbalarikan-cambench-open.hf.space/compare.html?lang=en) · [v0.3 pilot and limitations](docs/V03.md) · [Export from NX](docs/NX-EXPORT.md) · [Ten-task validation](docs/NX-TEN.md) · [Submit motion](docs/SUBMISSION.md) · [Understand scoring](docs/REPLAY.md) · [CAM-009 case study](docs/NX-009.md) · [Six more NX 2206 trials](docs/NX-BATCH.md)

Use the [local NX exporter](docs/NX-EXPORT.md) to convert saved projects to a single submission. The server reads one task at a time and accepts up to 100,000 records per task. Add `--extended` for the full set. The v0.2 ZIP schema remains valid.

## Test the evaluator

Use Python 3.12 in an isolated environment. Unit tests build their own fixtures. To score the development tasks, maintainers also need the matching reference set in a private directory. The server reads its location from `CAMBENCH_REFERENCES`. Do not put reference data under `space/`. Follow the [deployment guide](docs/SUBMISSION.md) for storage, authentication and consent.

~~~sh
python -m pip install -r requirements.txt pytest
python -m pytest -q
python tools/fetch_assets.py
python server.py
~~~

Open [the local service](http://127.0.0.1:7860/). The status endpoint shows which tasks can be scored. Local submissions stay off the leaderboard. Only a ranked deployment enables sign-in and publication.

## Try one task

1. Download the [50-task ZIP](https://huggingface.co/datasets/mikbalarikan/cambench-inputs/resolve/main/CAMBench-Open-v0.3.zip?download=true). Verify it using Python 3.10 or later and the standard library.
2. Extract the archive. Give the agent the CAM-001 directory and its prompt.en.txt or prompt.tr.txt.
3. Record the software, agent version, time budget and any human intervention. Keep the native CAM project and verification evidence in a separate run folder. Work in simulation.

~~~sh
python tools/check_inputs.py CAMBench-Open-v0.3.zip
~~~

Extended 50 contains 10 easy, 22 medium and 18 hard tasks. The original Core 10 subset is shown below.

| Level | Tasks | Main challenge |
| --- | --- | --- |
| Easy | CAM-001, 006, 009 | Slots, intersecting grooves and stepped bores |
| Medium | CAM-013, 032, 041, 042 | Flips, hole patterns, thin arms and perpendicular setups |
| Hard | CAM-045, 047, 050 | Ribs, angled holes and thin floors |

## Where files live

- **GitHub** hosts the gallery source, [evaluation protocol](PROTOCOL.md) and Python tools.
- **[Hugging Face Dataset](https://huggingface.co/datasets/mikbalarikan/cambench-inputs)** hosts the task inputs, drawings, prompts, source references and versioned archive.
- **[Hugging Face Space](https://huggingface.co/spaces/mikbalarikan/cambench-open)** serves the interactive gallery. The 3D views are display meshes. Use the STEP files for measurement.

## Run the interface locally

From a clone of this repository, restore the display assets from the pinned dataset revision. The helper verifies the SHA-256 digest of each file. Start an HTTP server and visit [localhost](http://127.0.0.1:8000/). The download links use Hugging Face.

~~~sh
python tools/fetch_assets.py
python -m http.server 8000 --bind 127.0.0.1 --directory space
~~~

## Türkçe

[Galeride](https://mikbalarikan-cambench-open.hf.space/?lang=tr) 50 parçayı inceleyebilirsiniz. İlk deneme için CAM-001 klasörünü ve prompt.tr.txt dosyasını ajana verin. [NX dışa aktarıcı](docs/NX-EXPORT.md) kayıtlı projeleri gönderim ZIP’ine dönüştürür. [3B karşılaştırma](https://mikbalarikan-cambench-open.hf.space/compare.html?lang=tr) iki hareket arşivini tarayıcınızda açar.

[Sonuçlar](https://mikbalarikan-cambench-open.hf.space/?lang=tr#runs) ekranında otonom ve insan destekli denemeler ayrı sıralanır. Varsayılan set 10 görev içerir. Deneysel 50 görev için `--extended` kullanın. Eksik ve reddedilen görevler sıfır puan alır. [NX pilotu](docs/V03.md) ilk 10 görevi kapsar. Ek 40 görev için girdi ve puanlama akışı sınandı.

## Credits

[Source revisions, licenses and notices](https://huggingface.co/datasets/mikbalarikan/cambench-inputs/blob/main/SOURCES.md) cover the original components from 4Pi-SMS, NavBotHub D1, JP01 and OpenPocket. The illustration above is derived from D1. [Türkişi Engineering](https://github.com/TurkisiEngineering/turkisi-cad-hub/tree/main/assets) supplies the Lacivert Çelik palette and KUMPAS identity.
