"""High-performance, thread-safe Prometheus metrics engine and registry for ProvenanceHub.

Conforms to OpenMetrics / Prometheus text exposition format (0.0.4).
Satisfies REQUIREMENTS.md (NFR-005) and DESIGN.md (Section 13: Observability).
"""

import threading
from collections import defaultdict
from typing import Any

# Default latency buckets (in seconds) tailored for high-performance sub-second APIs
DEFAULT_LATENCY_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)


def _format_labels(labels: dict[str, Any]) -> str:
    """Format dictionary of labels into Prometheus label string."""
    if not labels:
        return ""
    sorted_items = sorted(labels.items())
    formatted = [
        f'{k}="{str(v).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")}"'
        for k, v in sorted_items
    ]
    return "{" + ",".join(formatted) + "}"


class Counter:
    """Thread-safe Prometheus Counter metric."""

    def __init__(self, name: str, description: str, label_names: list[str] | tuple[str, ...]):
        self.name = name
        self.description = description
        self.label_names = tuple(label_names)
        self._values: dict[tuple[Any, ...], float] = defaultdict(float)
        self._lock = threading.Lock()

    def inc(self, labels: dict[str, Any] | None = None, value: float = 1.0) -> None:
        if value < 0:
            raise ValueError("Counter value increments must be non-negative")
        label_tuple = tuple(labels.get(k, "") for k in self.label_names) if labels else ()
        with self._lock:
            self._values[label_tuple] += value

    def get(self, labels: dict[str, Any] | None = None) -> float:
        label_tuple = tuple(labels.get(k, "") for k in self.label_names) if labels else ()
        with self._lock:
            return self._values.get(label_tuple, 0.0)

    def to_prometheus(self) -> str:
        lines = [
            f"# HELP {self.name} {self.description}",
            f"# TYPE {self.name} counter",
        ]
        with self._lock:
            if not self._values:
                # Output 0 when no data recorded yet
                labels_str = (
                    _format_labels(dict.fromkeys(self.label_names, "")) if self.label_names else ""
                )
                lines.append(f"{self.name}{labels_str} 0")
            else:
                for label_tuple, val in sorted(self._values.items()):
                    labels_dict = dict(zip(self.label_names, label_tuple, strict=False))
                    lines.append(f"{self.name}{_format_labels(labels_dict)} {val:g}")
        return "\n".join(lines)


class Gauge:
    """Thread-safe Prometheus Gauge metric."""

    def __init__(self, name: str, description: str, label_names: list[str] | tuple[str, ...]):
        self.name = name
        self.description = description
        self.label_names = tuple(label_names)
        self._values: dict[tuple[Any, ...], float] = defaultdict(float)
        self._lock = threading.Lock()

    def set(self, value: float, labels: dict[str, Any] | None = None) -> None:
        label_tuple = tuple(labels.get(k, "") for k in self.label_names) if labels else ()
        with self._lock:
            self._values[label_tuple] = float(value)

    def inc(self, labels: dict[str, Any] | None = None, value: float = 1.0) -> None:
        label_tuple = tuple(labels.get(k, "") for k in self.label_names) if labels else ()
        with self._lock:
            self._values[label_tuple] += value

    def dec(self, labels: dict[str, Any] | None = None, value: float = 1.0) -> None:
        label_tuple = tuple(labels.get(k, "") for k in self.label_names) if labels else ()
        with self._lock:
            self._values[label_tuple] -= value

    def get(self, labels: dict[str, Any] | None = None) -> float:
        label_tuple = tuple(labels.get(k, "") for k in self.label_names) if labels else ()
        with self._lock:
            return self._values.get(label_tuple, 0.0)

    def to_prometheus(self) -> str:
        lines = [
            f"# HELP {self.name} {self.description}",
            f"# TYPE {self.name} gauge",
        ]
        with self._lock:
            if not self._values:
                labels_str = (
                    _format_labels(dict.fromkeys(self.label_names, "")) if self.label_names else ""
                )
                lines.append(f"{self.name}{labels_str} 0")
            else:
                for label_tuple, val in sorted(self._values.items()):
                    labels_dict = dict(zip(self.label_names, label_tuple, strict=False))
                    lines.append(f"{self.name}{_format_labels(labels_dict)} {val:g}")
        return "\n".join(lines)


class Histogram:
    """Thread-safe Prometheus Histogram metric."""

    def __init__(
        self,
        name: str,
        description: str,
        label_names: list[str] | tuple[str, ...],
        buckets: tuple[float, ...] = DEFAULT_LATENCY_BUCKETS,
    ):
        self.name = name
        self.description = description
        self.label_names = tuple(label_names)
        self.buckets = tuple(sorted(buckets))
        self._counts: dict[tuple[Any, ...], dict[float, int]] = defaultdict(
            lambda: defaultdict(int)
        )
        self._sums: dict[tuple[Any, ...], float] = defaultdict(float)
        self._totals: dict[tuple[Any, ...], int] = defaultdict(int)
        self._lock = threading.Lock()

    def observe(self, value: float, labels: dict[str, Any] | None = None) -> None:
        label_tuple = tuple(labels.get(k, "") for k in self.label_names) if labels else ()
        with self._lock:
            self._sums[label_tuple] += value
            self._totals[label_tuple] += 1
            for b in self.buckets:
                if value <= b:
                    self._counts[label_tuple][b] += 1

    def to_prometheus(self) -> str:
        lines = [
            f"# HELP {self.name} {self.description}",
            f"# TYPE {self.name} histogram",
        ]
        with self._lock:
            if not self._totals:
                labels_dict = dict.fromkeys(self.label_names, "")
                for b in self.buckets:
                    b_labels = dict(labels_dict, le=str(b))
                    lines.append(f"{self.name}_bucket{_format_labels(b_labels)} 0")
                inf_labels = dict(labels_dict, le="+Inf")
                lines.append(f"{self.name}_bucket{_format_labels(inf_labels)} 0")
                lines.append(f"{self.name}_sum{_format_labels(labels_dict)} 0")
                lines.append(f"{self.name}_count{_format_labels(labels_dict)} 0")
            else:
                for label_tuple in sorted(self._totals.keys()):
                    labels_dict = dict(zip(self.label_names, label_tuple, strict=False))
                    # Buckets
                    for b in self.buckets:
                        count = self._counts[label_tuple][b]
                        b_labels = dict(labels_dict, le=str(b))
                        lines.append(f"{self.name}_bucket{_format_labels(b_labels)} {count}")
                    # +Inf bucket equals total
                    total = self._totals[label_tuple]
                    inf_labels = dict(labels_dict, le="+Inf")
                    lines.append(f"{self.name}_bucket{_format_labels(inf_labels)} {total}")
                    # Sum and count
                    sum_val = self._sums[label_tuple]
                    lines.append(f"{self.name}_sum{_format_labels(labels_dict)} {sum_val:.6f}")
                    lines.append(f"{self.name}_count{_format_labels(labels_dict)} {total}")
        return "\n".join(lines)


class PrometheusRegistry:
    """Central registry collecting and managing Prometheus metrics."""

    def __init__(self) -> None:
        self._metrics: dict[str, Counter | Gauge | Histogram] = {}
        self._lock = threading.Lock()

        # Initialize core ProvenanceHub platform metrics (DESIGN.md Section 13)
        self.api_requests = self.register_counter(
            "provenancehub_api_requests_total",
            "Total HTTP requests processed by ProvenanceHub Platform API",
            ["method", "endpoint", "status_code"],
        )
        self.api_latency = self.register_histogram(
            "provenancehub_api_latency_seconds",
            "HTTP request duration in seconds",
            ["method", "endpoint", "status_code"],
            buckets=DEFAULT_LATENCY_BUCKETS,
        )
        self.api_errors = self.register_counter(
            "provenancehub_api_errors_total",
            "Total HTTP errors encountered by ProvenanceHub Platform API",
            ["method", "endpoint", "error_type"],
        )
        self.training_registrations = self.register_counter(
            "provenancehub_training_registrations_total",
            "Total training runs registered on the platform",
            ["project_id", "status"],
        )
        self.model_promotions = self.register_counter(
            "provenancehub_model_promotions_total",
            "Total model version governance promotions",
            ["target_stage", "approved"],
        )
        self.storage_usage = self.register_gauge(
            "provenancehub_storage_usage_bytes",
            "S3/RustFS storage space consumed in bytes",
            ["bucket"],
        )
        self.sdk_failures = self.register_counter(
            "provenancehub_sdk_failures_total",
            "Total SDK client-side failures and error events",
            ["error_class", "endpoint"],
        )
        self.mcp_requests = self.register_counter(
            "provenancehub_mcp_requests_total",
            "Total MCP tool and resource requests processed",
            ["tool", "status"],
        )
        self.mcp_latency = self.register_histogram(
            "provenancehub_mcp_request_duration_seconds",
            "MCP tool and resource execution latency in seconds",
            ["tool"],
        )

    def register_counter(self, name: str, description: str, label_names: list[str]) -> Counter:
        with self._lock:
            metric = Counter(name, description, label_names)
            self._metrics[name] = metric
            return metric

    def register_gauge(self, name: str, description: str, label_names: list[str]) -> Gauge:
        with self._lock:
            metric = Gauge(name, description, label_names)
            self._metrics[name] = metric
            return metric

    def register_histogram(
        self,
        name: str,
        description: str,
        label_names: list[str],
        buckets: tuple[float, ...] = DEFAULT_LATENCY_BUCKETS,
    ) -> Histogram:
        with self._lock:
            metric = Histogram(name, description, label_names, buckets)
            self._metrics[name] = metric
            return metric

    def generate_metrics_text(self) -> str:
        with self._lock:
            sections = [metric.to_prometheus() for metric in self._metrics.values()]
        return "\n\n".join(sections) + "\n"


# Global singleton registry instance
_GLOBAL_REGISTRY = PrometheusRegistry()


def get_metrics_registry() -> PrometheusRegistry:
    """Retrieve the global Prometheus metrics registry."""
    return _GLOBAL_REGISTRY


def record_api_request(
    method: str, endpoint: str, status_code: int, duration_seconds: float
) -> None:
    """Record an API request occurrence and latency observation."""
    labels = {
        "method": method.upper(),
        "endpoint": endpoint,
        "status_code": str(status_code),
    }
    _GLOBAL_REGISTRY.api_requests.inc(labels)
    _GLOBAL_REGISTRY.api_latency.observe(duration_seconds, labels)


def record_api_error(method: str, endpoint: str, error_type: str) -> None:
    """Record an API error occurrence."""
    labels = {
        "method": method.upper(),
        "endpoint": endpoint,
        "error_type": error_type,
    }
    _GLOBAL_REGISTRY.api_errors.inc(labels)


def record_training_registration(project_id: str, status: str = "PENDING") -> None:
    """Record a training run registration event."""
    labels = {
        "project_id": str(project_id),
        "status": status.upper(),
    }
    _GLOBAL_REGISTRY.training_registrations.inc(labels)


def record_model_promotion(target_stage: str, approved: bool = True) -> None:
    """Record a model governance promotion event."""
    labels = {
        "target_stage": target_stage.upper(),
        "approved": "true" if approved else "false",
    }
    _GLOBAL_REGISTRY.model_promotions.inc(labels)


def set_storage_usage(bucket: str, size_bytes: int | float) -> None:
    """Set the storage space metric for a given S3/RustFS bucket."""
    _GLOBAL_REGISTRY.storage_usage.set(float(size_bytes), {"bucket": bucket})


def record_sdk_failure(error_class: str, endpoint: str) -> None:
    """Record a client-side SDK error or connection drop."""
    labels = {
        "error_class": error_class,
        "endpoint": endpoint,
    }
    _GLOBAL_REGISTRY.sdk_failures.inc(labels)


def record_mcp_request(tool: str, status: str, duration_seconds: float) -> None:
    """Record an MCP tool or resource execution count and latency."""
    _GLOBAL_REGISTRY.mcp_requests.inc({"tool": tool, "status": status})
    _GLOBAL_REGISTRY.mcp_latency.observe(duration_seconds, {"tool": tool})


def generate_prometheus_metrics() -> str:
    """Generate the full Prometheus text representation of all recorded metrics."""
    return _GLOBAL_REGISTRY.generate_metrics_text()
