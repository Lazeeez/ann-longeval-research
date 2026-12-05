//! Local diagnostic instrumentation; not part of the published CleanANN baseline.
//! Counts add-and-prune submissions, not edges retained after pruning.
use std::collections::BTreeMap;
use std::sync::{Mutex, OnceLock};

#[derive(Default)]
struct State {
    counters: BTreeMap<&'static str, u64>,
    depths: BTreeMap<String, u64>,
}

impl State {
    fn add(&mut self, key: &'static str, amount: u64) {
        *self.counters.entry(key).or_default() += amount;
    }

    fn bridge_depths(&mut self, depths: impl Iterator<Item = u32>, lower: u32, upper: u32) {
        let mut eligible = BTreeMap::<u32, u64>::new();
        self.add("bridge_calls", 1);
        for depth in depths {
            *self.depths.entry(depth.to_string()).or_default() += 1;
            self.add("bridge_visited", 1);
            if lower <= depth && depth < upper {
                *eligible.entry(depth).or_default() += 1;
            }
        }
        // Traversal records are unique: directed non-self pairs at the same eligible depth.
        self.add("bridge_eligible_pairs", eligible.values().map(|n| n * (n - 1)).sum());
    }
}

fn state() -> &'static Mutex<State> {
    static STATE: OnceLock<Mutex<State>> = OnceLock::new();
    STATE.get_or_init(|| Mutex::new(State::default()))
}

pub fn enabled() -> bool {
    static ENABLED: OnceLock<bool> = OnceLock::new();
    *ENABLED.get_or_init(|| std::env::var("ORYX_CLEANANN_DIAGNOSTICS").as_deref() == Ok("1"))
}

pub fn read_only() -> bool {
    static READ_ONLY: OnceLock<bool> = OnceLock::new();
    *READ_ONLY.get_or_init(|| std::env::var("ORYX_CLEANANN_READ_ONLY").as_deref() == Ok("1"))
}

pub fn heldout_start() -> Option<usize> {
    static START: OnceLock<Option<usize>> = OnceLock::new();
    *START.get_or_init(|| std::env::var("ORYX_CLEANANN_HELDOUT_START").ok().map(|value| {
        let start = value.parse::<usize>().expect("held-out start must be an integer");
        assert!(start > 0, "held-out start must be positive");
        start
    }))
}

pub fn read_only_query(index: usize) -> bool {
    read_only() || heldout_start().is_some_and(|start| index >= start)
}

pub fn add(key: &'static str, amount: u64) {
    if enabled() {
        state().lock().unwrap().add(key, amount);
    }
}

pub fn bridge_depths(depths: impl Iterator<Item = u32>, lower: u32, upper: u32) {
    if enabled() {
        state().lock().unwrap().bridge_depths(depths, lower, upper);
    }
}

pub fn get(key: &'static str) -> u64 {
    *state().lock().unwrap().counters.get(key).unwrap_or(&0)
}

pub fn emit(event: &'static str, index: usize) {
    if enabled() {
        let guard = state().lock().unwrap();
        // All keys are fixed identifiers or numeric strings; Debug maps are valid JSON here.
        eprintln!("ORYX_DIAG {{\"event\":\"{}\",\"index\":{},\"counters\":{:?},\"depth_histogram\":{:?}}}",
                  event, index, guard.counters, guard.depths);
    }
}

/// Tracks spawned tasks through completion, error, cancellation, or panic.
pub struct RepairTask {
    active: bool,
    finished: bool,
}

impl RepairTask {
    pub fn scheduled() -> Self {
        let active = enabled();
        if active {
            let mut guard = state().lock().unwrap();
            guard.add("repair_scheduled", 1);
            guard.add("repair_pending", 1);
        }
        Self { active, finished: false }
    }

    pub fn finish(mut self, success: bool) {
        if self.active {
            let mut guard = state().lock().unwrap();
            guard.add(if success { "repair_completed" } else { "repair_failed" }, 1);
            *guard.counters.entry("repair_pending").or_default() -= 1;
            self.active = false;
        }
        self.finished = true;
    }
}

impl Drop for RepairTask {
    fn drop(&mut self) {
        if self.active {
            let mut guard = state().lock().unwrap();
            if !self.finished {
                guard.add("repair_abandoned", 1);
            }
            *guard.counters.entry("repair_pending").or_default() -= 1;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn eligible_pairs_are_directed_nonself_and_respect_window() {
        let mut state = State::default();
        state.bridge_depths([0, 1, 1, 2, 2, 2, 3].into_iter(), 1, 3);
        assert_eq!(state.counters["bridge_eligible_pairs"], 8);
        assert_eq!(state.counters["bridge_visited"], 7);
        assert_eq!(state.depths["2"], 3);
    }

    #[test]
    fn disjoint_window_has_no_eligible_pairs() {
        let mut state = State::default();
        state.bridge_depths([2, 2, 2].into_iter(), 9, 3);
        assert_eq!(state.counters["bridge_eligible_pairs"], 0);
    }

    #[test]
    fn repair_lifecycle_records_errors_and_cancellation() {
        // This binary is invoked with ORYX_CLEANANN_DIAGNOSTICS=1.
        assert!(enabled());
        let one = RepairTask::scheduled();
        let two = RepairTask::scheduled();
        let three = RepairTask::scheduled();
        assert_eq!(get("repair_pending"), 3);
        one.finish(true);
        two.finish(false);
        drop(three);
        assert_eq!(get("repair_pending"), 0);
        assert_eq!(get("repair_completed"), 1);
        assert_eq!(get("repair_failed"), 1);
        assert_eq!(get("repair_abandoned"), 1);
    }
}
