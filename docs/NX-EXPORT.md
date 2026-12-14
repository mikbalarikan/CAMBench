# Siemens NX → CAMBench ZIP

Use the local exporter with saved, metric NX CAM projects. It reads the operations in Program Order, converts fixed-axis motion to absolute STEP coordinates and validates a new submission ZIP. It never posts a run or generates NC. The files stay on your machine.

The commands below use PowerShell from the [repository root](https://github.com/mikbalarikan/CAMBench). Use Python 3.12 or newer for the CLI. It uses only the standard library. Capturing a part additionally requires a local NX installation with CAM and NXOpen journal access. The journal was tested with Siemens NX 2206.

## Start with one saved project

1. Use the same absolute part coordinates as the input STEP. Generate all paths and save the metric project. Open only projects you trust. Check that Program Order contains exactly the operations you intend to evaluate.
2. Capture the operations into a new directory. This launches one batch session, reads the project and writes one metric CLSF file per operation. The journal never saves the project.

~~~powershell
$nx = "C:\Program Files\Siemens\NX2206\NXBIN\run_journal.exe"
python tools/nx_export.py .\CAM-001\cam.prt --runner $nx --prepare .\capture-001
~~~

3. Open `capture-001/assembly.json`. Confirm the task ID. Enter the actual stickout from the cutter tip to the holder and a cylindrical holder diameter for each listed tool, in millimetres. Record assumptions in your run evidence. The exporter reads diameter and cutting length from NX. It leaves mounting dimensions blank because tool length alone does not establish either value. An illustrative configuration for a single cutter is shown below.

~~~json
{
  "id": "CAM-001",
  "chord_mm": 0.004,
  "tools": {
    "T01_EM": {"stickout_mm": 35, "holder_diameter_mm": 40}
  }
}
~~~

4. Export the capture. Choose the correct assistance mode and public labels. Use a new output filename for every run.

~~~powershell
python tools/nx_export.py .\capture-001\capture.json -o .\trial.zip --agent "My agent" --backend "NX 2206" --mode assisted
python -m evaluator.validation .\trial.zip
~~~

## Repeat from NX or combine ten tasks

Keep each verified `assembly.json` beside the corresponding `cam.prt` to capture and package a new run with one command. A fresh temporary directory isolates each part. Give the script explicit file paths. A directory by itself selects its existing `motion.json` and does not launch NX.

~~~powershell
$parts = Get-ChildItem .\runs\CAM-*\cam.prt | Sort-Object FullName
python tools/nx_export.py $parts.FullName --runner $nx --complete --agent "My agent" --backend "NX 2206" --mode assisted -o .\ten.zip
~~~

You can mix saved projects, `capture.json` files and normalized motion files. By default `--complete` requires exactly the Core 10 task IDs. Add `--extended` to select Extended 50 and set the corresponding metadata. Use `--extended --complete` to require all 50. Partial submissions score zero on missing tasks.

When reusing tilted drill captures, rebuild the submission with v0.3.0. The CLSF converter retains nine decimal places during coordinate conversion to avoid artificial lateral drift. This change preserves the axial drill check. The CLI reports per-task counts and SHA-256 digests. It refuses to overwrite a ZIP. Keep a capture only while the project, operation order and tool definitions match. Recapture after changes. Only the submission ZIP belongs on the [Runs page](https://mikbalarikan-cambench-open.hf.space/#runs).

## Motion input for other journals

Each file uses this shape. The two points below illustrate the layout only. The first point starts a block. The Boolean on each subsequent point describes travel **to** that point. True means rapid. Axes point from the tool tip to the holder.

~~~json
{
  "id": "CAM-001",
  "frame": "absolute STEP XYZ",
  "units": "mm",
  "operations": [
    {"name": "FACE", "type": "flat", "diameter": 10, "flute_mm": 25,
     "stickout_mm": 35, "holder_diameter_mm": 40, "axis": [0,1,0],
     "points": [[0,30,0,true],[0,28,0,false]]}
  ]
}
~~~

Give a drill its included `point_angle` in degrees. Use `flat`, `ball` or `drill`. Each operation needs a unique name. The exporter preserves every supplied position, groups identical tool definitions, and validates the resulting archive before writing it.

## Scope and limits

The NX reader supports metric CLSF_STANDARD centerline GOTO, planar circles, helical arcs including TIMES, and DRILL cycles with CLEAR, FEDTO and AUTO return to the entering Z level. It maps MSYS to the absolute part frame. This assumes the target was never repositioned relative to STEP. Review clearance and cycle semantics in NX. Continuous changes in axis, tapping, other cycles, bull-nose tools and tool compensation are outside this subset. Retain separate evidence for fixtures, holders and stock transfer.

Arc segmentation uses a positive chord target from 0.0001 to 0.05 mm and a relative cap of 0.02 times radius. Set optional `relative_chord` in the range 0.0001 to 0.02 for tighter small-radius limits. Source rounding remains. The exporter rejects a sampled operation length differing from NX by more than 0.1%. This diagnostic cannot detect all orientation or placement errors.

The [submission limits](SUBMISSION.md) apply independently. No positions are discarded to fit a budget. A passing archive check verifies formatting. The server performs geometric replay after explicit upload and consent.

## Türkçe

NX projesini giriş STEP modeliyle aynı mutlak koordinatlarda kaydedin. İlk çalıştırmada `--prepare` ile takım yollarını ve takım bağlama şablonunu çıkarın. `assembly.json` içinde görev kodunu, takım çıkma boyunu ve tutucu çapını doğrulayın. Sonraki çalıştırmalarda bu dosyayı projenin yanında tutarak doğrudan `cam.prt` üzerinden ZIP üretebilirsiniz. On görev için `--complete` kullanın. Araç sıralamaya otomatik gönderim yapmaz.
