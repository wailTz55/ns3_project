# Encrypted Traffic Profiling and Fingerprinting Using Packet Metrics

Can VoIP, Web browsing and Video streaming traffic be told apart **from packet metadata alone**
(sizes, timing, direction), without looking at payloads? This project simulates the three classes,
captures packets, extracts packet/flow/window metrics, trains four classical classifiers on **held-out
simulation runs**, and presents everything in a Streamlit dashboard.

> **Honesty notes**
> * The traffic is **simulated and NOT encrypted** (synthetic payloads). No TLS/QUIC is implemented.
>   The experiment is *metadata-based profiling*; payloads are never inspected.
> * Results on synthetic traffic say nothing about real-world generalisation.
> * **Verification status in the delivery environment** (no ns-3, no network): the ns-3 C++ code
>   (`simulation/traffic-analysis.cc`) was written but **could not be compiled or run there**.
>   The rest of the pipeline was run end-to-end on PCAPs from a clearly-labelled Python
>   **surrogate generator**. Every dataset records its `backend` (`ns3` or `python-surrogate`) and the
>   dashboard shows a warning for surrogate data. See "Verification status" below.

## Architecture

```
 VoIP clients  (UDP :5004, 160 B / 20 ms, echoed)  \
 Web clients   (TCP :8080, HTTP-like req/resp)      >-- p2p --> ROUTER --(bottleneck p2p)--> SERVER
 Video clients (TCP :8081, DASH-like segments)     /                                      (pcap here)
```
Client *i* has class `i mod 3` (VoIP, Web, Video); `--clientsPerClass` clients per class (default 2).

```
traffic-fingerprinting/
├── simulation/  traffic-analysis.cc (ns-3) · surrogate_generator.py · run_simulation.py
│                config/default_experiment.json · results/{pcap,flowmon,config,logs}
├── analysis/    extract_metrics.py · feature_engineering.py · validate_datasets.py
│                exploratory_analysis.py · train_models.py · evaluate_models.py · pcap_io.py · flowmon_summary.py
├── dashboard/   app.py (overview) · pages/ (5 more pages) · utils.py
├── data/        packet_metrics.csv · flow_metrics.csv · window_metrics.csv · window_metrics_5s.csv
├── models/      <experiment>__<model>.joblib · best_model.joblib
├── outputs/     charts/ · reports/
├── tests/       smoke_dashboard.py · test_flowmon_parser.py
├── run_pipeline.sh · requirements.txt
```

## Technologies
ns-3 (C++), Python 3, Scapy, pandas/NumPy, scikit-learn, Matplotlib, Plotly, Streamlit.

## Installation

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```
Scapy is optional for the pipeline: if it is missing, a built-in, metadata-only PCAP parser with the same
output schema is used (`--reader scapy|builtin|auto`).

### ns-3 requirements
* ns-3 **3.36 or newer** (CMake-based `./ns3` script) recommended; the older `./waf` flow is also detected.
* Build it once (`./ns3 configure --enable-examples && ./ns3 build`), a C++17 compiler, CMake ≥ 3.13.
* Point the pipeline at it: `export NS3_DIR=$HOME/ns-3-dev` (or `--ns3-dir`). Common locations are auto-searched.
* `run_simulation.py` copies `traffic-analysis.cc` to `$NS3_DIR/scratch/`, compiles it
  (`./ns3 run "traffic-analysis --PrintHelp"`; if the new scratch file isn't found run `./ns3 configure` once),
  then runs it once per experiment run. Build output: `simulation/results/logs/ns3_build.log`.
* Manual run of a single simulation:
  ```bash
  mkdir -p /tmp/res/{pcap,flowmon,config,logs}
  cd $NS3_DIR && ./ns3 run "traffic-analysis --duration=30 --seed=1 --run=1 --outDir=/tmp/res --runId=run_001"
  ```
  Parameters: `--duration --clientsPerClass --accessRate --accessDelay --bottleneckRate --bottleneckDelay
  --voipPacketSize --voipIntervalMs --voipStart/--webStart/--videoStart --startJitter --stopTime
  --tcpSegSize --videoMbps --videoSegDur --webThink --seed --run --outDir --runId`.

## Running

```bash
./run_pipeline.sh                                   # auto backend, defaults (10 runs x 60 s x 6 clients)
BACKEND=ns3 NS3_DIR=~/ns-3-dev RUNS=12 DURATION=90 ./run_pipeline.sh
BACKEND=surrogate RUNS=4 DURATION=20 ./run_pipeline.sh   # quick test without ns-3
streamlit run dashboard/app.py                      # dashboard
```
Individual steps: `python3 simulation/run_simulation.py`, `analysis/extract_metrics.py [--window 1 --extra-windows 5]`,
`analysis/validate_datasets.py`, `analysis/exploratory_analysis.py`, `analysis/train_models.py`,
`analysis/evaluate_models.py`. All paths are resolved relative to the files, so the cwd does not matter.
`BACKEND=auto` falls back to the surrogate (with a loud banner) if ns-3 is not found; use `BACKEND=ns3` to forbid that.

Network conditions (bottleneck rate/delay) are cycled across runs (`network_conditions` in the config); the
RNG uses `seed = base_seed` and `run = run index` (ns-3's recommended independent-replication scheme).

## Traffic models (assumptions / limitations)
* **VoIP**: `UdpEchoClient/Server`; 160 B UDP payload every 20 ms, echoed (one symmetric 5-tuple). No jitter, silence suppression or RTP header.
* **Web**: persistent TCP connection; pages of 1-8 objects, log-normal sizes (median ≈ 18 KB, clipped 0.4 KB-2 MB),
  50 ms mean gaps, exponential reading time (mean 3 s). No parallel connections, no TLS handshake, no caching.
* **Video**: DASH-like; 2 s segments, 3-rung ladder (0.35/0.65/1.0 × top bitrate), VBR factor (log-normal σ=0.25),
  startup burst then ON/OFF to keep a 12 s buffer, throughput-based bitrate adaptation.
* TCP segment size 1448 B (MTU 1500). Capture at the server-side NIC of the router-server link (PPP link type).

## Extracted metrics
| Level | Metrics |
|---|---|
| Packet (`packet_metrics.csv`) | timestamp, on-wire size `pkt_len`, `ip_len`, protocol, ports, direction (up = client→server), TCP flags, `payload_len` (length only), per-flow **IAT**, flow id, label |
| Flow (`flow_metrics.csv`) | packet/byte counts, mean/std/min/max size, mean/std/min/max IAT, duration, packet rate, throughput, up/down packets & bytes, protocol |
| Window (`window_metrics*.csv`) | the same statistics per (flow, window) for a configurable window (default 1 s, plus 5 s); `packet_rate = packets/W`, `throughput_bps = 8·bytes/W` |

* IAT is computed **per flow**, chronologically (both directions of the same 5-tuple); first packet of a flow has no IAT.
* Flow id = `run|proto|clientIP:port>serverIP:serverPort`. Ground-truth **labels** come from the server port in
  the run config and are used only as labels. Direction uses the server IP.
* Windows are aligned to simulation time; windows where a flow sent nothing are not stored (documented limitation).
* TCP-to-UDP distribution: `dataset_summary.json`, overview page.

## Machine-learning methodology
* Input: window rows. **Features** (17): size stats, IAT stats, rates, up/down counts and fractions, `is_tcp`.
  **Ports, IPs, flow/run ids, timestamps and labels are never inputs.**
* Models: Random Forest, Decision Tree, kNN, RBF-SVM (all `StandardScaler` pipelines; class-balanced where supported).
* **Split by simulation run** (default 30 % of runs held out). Training CV is GroupKFold by run. The best model is
  chosen by training-CV macro-F1, never by the test set. All models are scored on the *same* test windows.
* Two experiments: `main` and `no_protocol` (drops `is_tcp`, an ablation).
* Metrics: accuracy, macro/weighted precision/recall/F1, per-class metrics, confusion matrices, classification reports,
  RF impurity + permutation importance. Saved in `outputs/reports/`, models in `models/`.

## Verification status (what was actually executed)
Environment: Ubuntu 24.04, Python 3.12, **no ns-3, no CMake, no internet, Scapy/Plotly/Streamlit not installed**.

| Component | Status |
|---|---|
| `traffic-analysis.cc` (ns-3) | **Written, NOT compiled, NOT run.** Expect to possibly fix minor API/compile issues on your ns-3 version. |
| FlowMonitor XML generation | In the ns-3 code; **not executed**. Parser tested only on a hand-written sample XML. |
| Surrogate generator → PCAP (PPP link type, like ns-3) | Run; 10 runs, ~520k packets; extracted counts match generator counts exactly. |
| Metric extraction (built-in reader) | Run. **Scapy reader path is written but untested** (Scapy not installable here). |
| Dataset validation (25 checks) | All critical checks pass. |
| EDA, training, evaluation | Run end-to-end (≈ 30 s total). |
| Dashboard | Python logic of all 6 pages executed with stubbed Streamlit/Plotly (`tests/smoke_dashboard.py`, several widget selections, 0 failures). **Not launched with real Streamlit/Plotly**, so rendering and real Plotly/Streamlit API usage are unverified. |

### Results obtained on the surrogate data (NOT ns-3; 7 train runs / 3 test runs, 825 test windows)
Majority-class accuracy 44.2 %.

| Model | Accuracy | Macro-F1 |
|---|---|---|
| Random Forest | 0.972 | 0.961 |
| Decision Tree | 0.966 | 0.953 |
| kNN | 0.921 | 0.880 |
| SVM (RBF) | 0.891 | 0.855 |

VoIP is separated perfectly (fixed size/interval, symmetric); essentially all errors are Web↔Video confusions
(e.g. RF: 15 Web windows predicted as Video, 8 Video as Web). Removing `is_tcp` changes nothing
(RF 0.975), i.e. size/timing/direction already identify VoIP. These numbers describe *this synthetic generator*; re-run with
ns-3 for ns-3 results (they will differ). Only 3 test runs → wide uncertainty.

## Limitations and future work
Synthetic, unencrypted, simplified application models; one topology family; few runs; clean class structure;
evaluation on the generator family used for training; empty windows omitted; surrogate TCP is analytical, not a real stack.
Future: real TLS 1.3 handshakes/record padding, QUIC/HTTP-3, real encrypted captures, unknown-class (open-set) detection,
cross-network generalisation, concept drift, privacy-preserving analysis and defences (padding, shaping).
