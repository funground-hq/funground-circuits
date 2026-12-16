//! funground-circuits-repath: vendored Repath (`third_party/repath`, MIT) for desktop Python.
//!
//! The calls are those of Repath's own WebAssembly binding (`repath-wasm`), in Python's spelling, so
//! `funground_circuits/repath_engine.py` drives the desktop and Play (Pyodide, through the WebAssembly) the same way:
//!
//! | WebAssembly (Play)  | this module (desktop) |
//! |---------------------|-----------------------|
//! | `new Simulation(j)` | `Simulation(j)`       |
//! | `operatingPoint()`  | `operating_point()`   |
//! | `beginLive(step)`   | `begin_live(step)`    |
//! | `setLiveMaxStep(s)` | `set_live_max_step(s)` |
//! | `advance(until)`    | `advance(until)`      |
//! | `time()`, `signal(i)`, `current(i)` | the same |
//! | `liveTime()`        | `live_time()`         |
//!
//! Results that are records come back as JSON text, as from the WebAssembly; traces as lists of floats.
//! Story FC-S-011 (the Repath gate); design note `docs/developer/Repath_Engine.md`.
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use repath_core::prelude::*;
use repath_core::solver::Running;
use serde::Serialize;

fn value_error<E: std::fmt::Display>(e: E) -> PyErr {
    PyValueError::new_err(e.to_string())
}

#[derive(Serialize)]
struct Failure {
    name: String,
    time: f64,
    peak: f64,
    rated: f64,
}

#[derive(Serialize)]
struct Stats {
    accepted_steps: usize,
    rejected_steps: usize,
    newton_iterations: usize,
}

/// What a run, or one piece of one, says about itself (the fields `repath-wasm` gives that funground uses).
#[derive(Serialize)]
struct RunMeta {
    unknown_names: Vec<String>,
    element_names: Vec<String>,
    node_count: usize,
    point_count: usize,
    failures: Vec<Failure>,
    stats: Stats,
}

fn meta_of(result: &TransientResult, with_names: bool) -> RunMeta {
    RunMeta {
        unknown_names: if with_names { result.unknown_names.clone() } else { Vec::new() },
        element_names: if with_names { result.element_names.clone() } else { Vec::new() },
        node_count: result.node_count,
        point_count: result.time.len(),
        failures: result
            .failures
            .iter()
            .map(|f| Failure { name: f.name.clone(), time: f.time, peak: f.peak, rated: f.rated })
            .collect(),
        stats: Stats {
            accepted_steps: result.stats.accepted_steps,
            rejected_steps: result.stats.rejected_steps,
            newton_iterations: result.stats.newton_iterations,
        },
    }
}

#[pyclass(unsendable)]
struct Simulation {
    circuit: Circuit,
    simulator: Simulator,
    result: Option<TransientResult>,
    running: Option<Running>,
}

#[pymethods]
impl Simulation {
    /// A simulation of a netlist, given as JSON text (Repath's netlist format).
    #[new]
    fn new(netlist_json: &str) -> PyResult<Self> {
        let netlist: Netlist = serde_json::from_str(netlist_json).map_err(value_error)?;
        let circuit = netlist.compile().map_err(value_error)?;
        Ok(Self { circuit, simulator: Simulator::default(), result: None, running: None })
    }

    /// The DC operating point: JSON `{names, values, node_count, iterations}`.
    fn operating_point(&mut self) -> PyResult<String> {
        #[derive(Serialize)]
        struct Op {
            names: Vec<String>,
            values: Vec<f64>,
            node_count: usize,
            iterations: usize,
        }
        let op = self.simulator.operating_point(&mut self.circuit).map_err(value_error)?;
        serde_json::to_string(&Op {
            names: op.unknown_names,
            values: op.solution,
            node_count: op.node_count,
            iterations: op.iterations,
        })
        .map_err(value_error)
    }

    /// Start a live run with steps no longer than `max_step` seconds. Returns the run's metadata (with names) and
    /// keeps the one sample at t = 0 for `time`, `signal` and `current`. The same settings as `repath-wasm`.
    fn begin_live(&mut self, max_step: f64) -> PyResult<String> {
        let step = if max_step > 0.0 { max_step } else { 1e-6 };
        let mut cfg = TransientConfig::new(step * 200.0);
        cfg.max_step = step;
        cfg.initial_step = step / 5.0;
        let (run, result) =
            self.simulator.begin_transient(&mut self.circuit, cfg).map_err(value_error)?;
        let meta = meta_of(&result, true);
        self.running = Some(run);
        self.result = Some(result);
        serde_json::to_string(&meta).map_err(value_error)
    }

    /// Carry the live run to `until` seconds from its start. Keeps only the samples solved in this call.
    fn advance(&mut self, until: f64) -> PyResult<String> {
        let run = self.running.as_mut().ok_or_else(|| value_error("no live run has been started"))?;
        let chunk =
            self.simulator.advance_transient(&mut self.circuit, run, until).map_err(value_error)?;
        let meta = meta_of(&chunk, false);
        self.result = Some(chunk);
        serde_json::to_string(&meta).map_err(value_error)
    }

    /// Change the live run's step ceiling from here on, in seconds. False when no live run has begun.
    fn set_live_max_step(&mut self, step: f64) -> bool {
        match self.running.as_mut() {
            Some(run) => {
                run.set_max_step(step);
                true
            }
            None => false,
        }
    }

    /// How far the live run has got, in seconds from its start.
    fn live_time(&self) -> f64 {
        self.running.as_ref().map_or(0.0, |r| r.time())
    }

    /// The times of the samples kept.
    fn time(&self) -> Vec<f64> {
        self.result.as_ref().map(|r| r.time.clone()).unwrap_or_default()
    }

    /// One unknown (by its index in `unknown_names`) at each sample kept.
    fn signal(&self, index: usize) -> Vec<f64> {
        self.result.as_ref().map(|r| r.signal(index)).unwrap_or_default()
    }

    /// The current through one element (by its index in `element_names`) at each sample kept.
    fn current(&self, index: usize) -> Vec<f64> {
        self.result.as_ref().map(|r| r.current_signal(index)).unwrap_or_default()
    }
}

/// The vendored Repath's version.
#[pyfunction]
fn version() -> String {
    env!("CARGO_PKG_VERSION").to_string() + "+repath-748c75f"
}

#[pymodule]
fn funground_circuits_repath(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<Simulation>()?;
    m.add_function(wrap_pyfunction!(version, m)?)
}
