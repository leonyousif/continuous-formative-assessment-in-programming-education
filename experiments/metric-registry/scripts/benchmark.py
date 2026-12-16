"""In-memory wrapper overhead only; same observation/render functions and data."""
from __future__ import annotations

import gc
from importlib import import_module
import platform
import statistics
import sys
from time import perf_counter_ns

from prototype.core import observe, render_card
from prototype.demo import build_registry, scenarios
from scripts.run_output import run_dir
from prototype.configuration import BASELINE, EXTENSIONS
from scripts.capture_inputs import write_json


class DirectDefinitions:
    """Known fixed definitions, without Registry compatibility validation."""
    def __init__(self):
        self.metrics, self.presentations = {}, {}

    def register_metric(self, definition):
        self.metrics[definition.identifier] = definition

    def register_presentation(self, definition):
        self.presentations[definition.identifier] = definition


def build_direct():
    definitions = DirectDefinitions()
    for module, _, _ in BASELINE + EXTENSIONS:
        import_module(module).register(definitions)
    return definitions


def run():
    contexts = [context for _, context in scenarios()]
    entries = BASELINE + EXTENSIONS
    registry, _ = build_registry(True)
    direct = build_direct()
    pairs = [(direct.metrics[mid], direct.presentations[pid]) for _, mid, pid in entries]

    def extraction_registry():
        return [registry.observe(mid, context) for context in contexts for _, mid, _ in entries]

    def extraction_direct():
        return [observe(metric, context) for context in contexts for metric, _ in pairs]

    observations = extraction_direct()

    def rendering_registry():
        return [registry.render(mid, pid, observations[i * len(entries) + j])
                for i in range(len(contexts)) for j, (_, mid, pid) in enumerate(entries)]

    def rendering_direct():
        return [render_card(metric, observations[i * len(entries) + j], presenter)
                for i in range(len(contexts)) for j, (metric, presenter) in enumerate(pairs)]

    def pipeline_registry():
        current, _ = build_registry(True)
        return [current.render(mid, pid, current.observe(mid, context))
                for context in contexts for _, mid, pid in entries]

    def pipeline_direct():
        current = build_direct()
        return [render_card(current.metrics[mid], observe(current.metrics[mid], context), current.presentations[pid])
                for context in contexts for _, mid, pid in entries]

    assert extraction_registry() == extraction_direct()
    assert rendering_registry() == rendering_direct()
    assert pipeline_registry() == pipeline_direct()
    comparisons = {
        'registration': (lambda: build_registry(True)[0], build_direct),
        'extraction_7_records_2_metrics': (extraction_registry, extraction_direct),
        'rendering_14_cards': (rendering_registry, rendering_direct),
        'combined_register_extract_render': (pipeline_registry, pipeline_direct),
    }
    samples, batch, warmup = 31, 200, 30
    result = {'python': sys.version, 'platform': platform.platform(),
              'timer': 'perf_counter_ns', 'samples': samples, 'batch_iterations': batch,
              'warmup_iterations_per_path': warmup, 'records_per_workload': len(contexts),
              'metrics_per_record': len(entries), 'all_outputs_equal': True,
              'excludes': ['file I/O', 'context validation/freezing', 'calculator execution',
                           'module cold imports', 'Moodle', 'scheduler wait', 'browser rendering'],
              'comparison': 'Registry validation/lookup/dispatch versus direct fixed-definition calls; '
                            'shared observe/render_card functions preserve equivalent semantics.', 'stages': {}}

    def measure(function):
        start = perf_counter_ns()
        for _ in range(batch):
            function()
        return (perf_counter_ns() - start) / batch / 1000

    def summary(values):
        ordered = sorted(values)
        return {'median_us': statistics.median(values), 'min_us': min(values), 'max_us': max(values),
                'p05_us': ordered[int((len(ordered) - 1) * .05)],
                'p95_us': ordered[int((len(ordered) - 1) * .95)],
                'stdev_us': statistics.stdev(values), 'samples_us': values}

    for name, (registered, plain) in comparisons.items():
        for _ in range(warmup):
            registered()
            plain()
        observed = {'registry': [], 'direct': []}
        enabled = gc.isenabled()
        gc.disable()
        try:
            for sample in range(samples):
                order = [('registry', registered), ('direct', plain)]
                if sample % 2:
                    order.reverse()
                for key, function in order:
                    observed[key].append(measure(function))
        finally:
            if enabled:
                gc.enable()
        paired = [a - b for a, b in zip(observed['registry'], observed['direct'])]
        result['stages'][name] = {key: summary(values) for key, values in observed.items()}
        result['stages'][name]['paired_delta'] = summary(paired)
        print(f"{name}: registry {statistics.median(observed['registry']):.3f} us; "
              f"direct {statistics.median(observed['direct']):.3f} us; paired median delta {statistics.median(paired):.3f} us")
    write_json(run_dir() / 'benchmark.json', result)


if __name__ == '__main__':
    run()
