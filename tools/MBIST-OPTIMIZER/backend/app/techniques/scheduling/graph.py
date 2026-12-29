"""Memory graph. Proximity is k-nearest neighbours because the CSV has no connectivity list."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from sklearn.neighbors import NearestNeighbors

from app.techniques.scheduling.inventory import CATEGORICAL_FEATURES, NUMERIC_FEATURES, Inventory

EDGE_TYPES = (
    "physical_proximity",
    "shared_controller",
    "shared_power_domain",
    "shared_irdrop_zone",
)
DEFAULT_KNN_K = 8


@dataclass
class MemoryGraph:
    n: int
    knn_k: int
    numeric: np.ndarray
    numeric_mean: np.ndarray
    numeric_std: np.ndarray
    category_names: tuple[str, ...]
    category_codes: np.ndarray
    category_cardinalities: list[int]
    edge_index: np.ndarray
    edge_type: np.ndarray
    issues: list[str]
    notes: list[str]

    def edge_counts(self) -> dict[str, int]:
        counts = {name: 0 for name in EDGE_TYPES}
        if self.edge_type.size == 0:
            return counts
        for index, name in enumerate(EDGE_TYPES):
            counts[name] = int(np.sum(self.edge_type == index))
        return counts


def build_memory_graph(inventory: Inventory, knn_k: int = DEFAULT_KNN_K) -> MemoryGraph:
    issues = list(inventory.issues)
    notes = [
        "test_power_mw is a synthetic per-memory estimate, not measured silicon power.",
        "Physical edges are directed k-nearest neighbours on x_mm and y_mm. The dataset has no netlist.",
        "Shared controller, power-domain, and IR-drop edges are bidirectional cliques of the stored labels.",
        "Numeric features are z-scored on this inventory. There is no held-out memory population.",
    ]
    if knn_k < 1:
        issues.append("knn_k must be at least 1.")
    if not inventory.ok:
        return _empty_graph(inventory, knn_k, issues, notes)
    normalized, mean, std = _normalize(inventory.numeric)
    codes, cards = _encode_categories(inventory)
    sources: list[int] = []
    targets: list[int] = []
    types: list[int] = []
    _add_knn(inventory, knn_k, sources, targets, types)
    _add_group_edges(inventory.controller, 1, sources, targets, types)
    _add_group_edges(inventory.domain, 2, sources, targets, types)
    _add_group_edges(inventory.zone, 3, sources, targets, types)
    edge_index = np.asarray([sources, targets], dtype=np.int64) if sources else np.zeros((2, 0), dtype=np.int64)
    edge_type = np.asarray(types, dtype=np.int64)
    graph = MemoryGraph(
        n=inventory.n,
        knn_k=knn_k,
        numeric=normalized,
        numeric_mean=mean,
        numeric_std=std,
        category_names=CATEGORICAL_FEATURES,
        category_codes=codes,
        category_cardinalities=cards,
        edge_index=edge_index,
        edge_type=edge_type,
        issues=issues,
        notes=notes,
    )
    graph.issues.extend(validate_graph(graph))
    return graph


def validate_graph(graph: MemoryGraph) -> list[str]:
    issues: list[str] = []
    if graph.n < 0:
        issues.append("Node count is negative.")
    if graph.numeric.shape[0] != graph.n:
        issues.append("Numeric feature rows do not match the node count.")
    if graph.category_codes.shape[0] != graph.n:
        issues.append("Categorical feature rows do not match the node count.")
    if graph.numeric.size and not np.isfinite(graph.numeric).all():
        issues.append("Normalized node features contain non-finite values.")
    if graph.edge_index.ndim != 2 or graph.edge_index.shape[0] != 2:
        issues.append("Edge index must have shape [2, E].")
    elif graph.edge_index.shape[1] != graph.edge_type.shape[0]:
        issues.append("Edge types do not match the edge count.")
    elif graph.edge_index.size:
        if int(graph.edge_index.min()) < 0 or int(graph.edge_index.max()) >= graph.n:
            issues.append("An edge endpoint is not a valid node id.")
        if np.any(graph.edge_index[0] == graph.edge_index[1]):
            issues.append("A self-loop is present.")
        unknown = set(np.unique(graph.edge_type).tolist()) - set(range(len(EDGE_TYPES)))
        if unknown:
            issues.append("Unknown edge type id: " + ", ".join(str(item) for item in sorted(unknown)))
    return issues


def _empty_graph(inventory: Inventory, knn_k: int, issues: list[str], notes: list[str]) -> MemoryGraph:
    return MemoryGraph(
        n=inventory.n,
        knn_k=knn_k,
        numeric=np.zeros((inventory.n, len(NUMERIC_FEATURES))),
        numeric_mean=np.zeros(len(NUMERIC_FEATURES)),
        numeric_std=np.ones(len(NUMERIC_FEATURES)),
        category_names=CATEGORICAL_FEATURES,
        category_codes=np.zeros((inventory.n, len(CATEGORICAL_FEATURES)), dtype=np.int64),
        category_cardinalities=[0 for _ in CATEGORICAL_FEATURES],
        edge_index=np.zeros((2, 0), dtype=np.int64),
        edge_type=np.zeros(0, dtype=np.int64),
        issues=issues,
        notes=notes,
    )


def _normalize(numeric: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    mean = numeric.mean(axis=0)
    std = numeric.std(axis=0)
    safe = np.where(std < 1e-12, 1.0, std)
    normalized = (numeric - mean) / safe
    normalized[:, std < 1e-12] = 0.0
    return normalized, mean, safe


def _encode_categories(inventory: Inventory) -> tuple[np.ndarray, list[int]]:
    codes = np.zeros((inventory.n, len(CATEGORICAL_FEATURES)), dtype=np.int64)
    cards: list[int] = []
    for column, name in enumerate(CATEGORICAL_FEATURES):
        values = inventory.categories[name]
        uniques = sorted(set(values))
        mapping = {value: index for index, value in enumerate(uniques)}
        codes[:, column] = [mapping[value] for value in values]
        cards.append(len(uniques))
    return codes, cards


def _add_knn(inventory: Inventory, knn_k: int, sources: list[int], targets: list[int], types: list[int]) -> None:
    if inventory.n < 2:
        return
    neighbours = min(knn_k, inventory.n - 1)
    coords = np.column_stack([inventory.x_mm, inventory.y_mm])
    model = NearestNeighbors(n_neighbors=neighbours + 1, metric="euclidean")
    model.fit(coords)
    indices = model.kneighbors(coords, return_distance=False)
    for source, row in enumerate(indices):
        for target in row[1:]:
            sources.append(source)
            targets.append(int(target))
            types.append(0)


def _add_group_edges(labels: list[str], edge_type: int, sources: list[int], targets: list[int], types: list[int]) -> None:
    groups: dict[str, list[int]] = {}
    for index, label in enumerate(labels):
        groups.setdefault(label, []).append(index)
    for members in groups.values():
        if len(members) < 2:
            continue
        for left, source in enumerate(members):
            for target in members[left + 1 :]:
                sources.extend((source, target))
                targets.extend((target, source))
                types.extend((edge_type, edge_type))


def graph_summary(graph: MemoryGraph) -> dict:
    return {
        "node_count": graph.n,
        "knn_k": graph.knn_k,
        "numeric_features": list(NUMERIC_FEATURES),
        "categorical_features": list(graph.category_names),
        "category_cardinalities": {
            name: graph.category_cardinalities[index] for index, name in enumerate(graph.category_names)
        },
        "numeric_normalization": "z-score on this inventory; constant columns are stored as 0",
        "categorical_encoding": "integer codes, embedded inside the GNN",
        "edge_types": list(EDGE_TYPES),
        "edge_counts": graph.edge_counts(),
        "edge_count": int(graph.edge_type.size),
        "validation_ok": not graph.issues,
        "issues": list(graph.issues),
        "notes": list(graph.notes),
        "synthetic_power": True,
        "measured_silicon_power": False,
    }


def sample_graph_view(
    inventory: Inventory,
    graph: MemoryGraph,
    edge_types: list[str],
    max_nodes: int,
    max_edges_per_type: int,
    seed: int,
) -> dict:
    """A display sample. The graph object used by the scheduler is not modified."""
    unknown = [name for name in edge_types if name not in EDGE_TYPES]
    if unknown:
        raise ValueError("Unknown edge type: " + ", ".join(unknown))
    chosen_count = min(max_nodes, graph.n)
    rng = np.random.default_rng(seed)
    chosen = np.sort(rng.choice(graph.n, size=chosen_count, replace=False)) if graph.n else np.zeros(0, dtype=int)
    membership = np.zeros(graph.n, dtype=bool)
    membership[chosen] = True
    nodes = [_display_node(inventory, int(index)) for index in chosen]
    edges: list[dict] = []
    for name in edge_types:
        type_id = EDGE_TYPES.index(name)
        if graph.edge_index.size == 0:
            continue
        mask = (graph.edge_type == type_id) & membership[graph.edge_index[0]] & membership[graph.edge_index[1]]
        picked = np.flatnonzero(mask)
        if picked.size > max_edges_per_type:
            picked = np.sort(rng.choice(picked, size=max_edges_per_type, replace=False))
        for edge in picked.tolist():
            edges.append(
                {
                    "source": int(graph.edge_index[0, edge]),
                    "target": int(graph.edge_index[1, edge]),
                    "edge_type": name,
                }
            )
    return {
        "display_only": True,
        "scheduler_graph_unchanged": True,
        "node_count_in_engine": graph.n,
        "displayed_node_count": len(nodes),
        "edge_counts_in_engine": graph.edge_counts(),
        "displayed_edge_count": len(edges),
        "edge_types": list(edge_types),
        "seed": seed,
        "max_nodes": max_nodes,
        "max_edges_per_type": max_edges_per_type,
        "nodes": nodes,
        "edges": edges,
        "synthetic_power": True,
        "measured_silicon_power": False,
        "notes": [
            "This is a seeded display sample. The GNN and the scheduler still use the full graph.",
            "test_power_mw on a node is a synthetic estimate, not measured silicon power.",
        ],
    }


def apply_saved_preprocessing(inventory: Inventory, preprocessing: dict) -> MemoryGraph:
    """Normalize and encode with the statistics stored in a checkpoint. Does not refit them."""
    issues = list(inventory.issues)
    notes = [
        "Numeric features use the mean and standard deviation saved with the checkpoint.",
        "Categorical codes use the mappings saved with the checkpoint.",
        "test_power_mw remains a synthetic estimate, not measured silicon power.",
    ]
    if list(preprocessing.get("numeric_features", [])) != list(NUMERIC_FEATURES):
        issues.append("Numeric feature order does not match the checkpoint.")
    if list(preprocessing.get("categorical_features", [])) != list(CATEGORICAL_FEATURES):
        issues.append("Categorical feature order does not match the checkpoint.")
    if list(preprocessing.get("edge_types", [])) != list(EDGE_TYPES):
        issues.append("Graph edge construction does not match the checkpoint.")
    mean = np.asarray(preprocessing.get("numeric_mean", []), dtype=np.float64)
    std = np.asarray(preprocessing.get("numeric_std", []), dtype=np.float64)
    if mean.shape != (len(NUMERIC_FEATURES),) or std.shape != (len(NUMERIC_FEATURES),):
        issues.append("Normalization statistics do not match the feature count.")
    mappings = preprocessing.get("categorical_mappings", {})
    codes = np.zeros((inventory.n, len(CATEGORICAL_FEATURES)), dtype=np.int64)
    cards: list[int] = []
    for column, name in enumerate(CATEGORICAL_FEATURES):
        mapping = mappings.get(name)
        if not isinstance(mapping, dict):
            issues.append(f"Categorical mapping for {name} is missing.")
            cards.append(0)
            continue
        cards.append(len(mapping))
        for value in inventory.categories.get(name, []):
            if value not in mapping:
                issues.append(f"Unknown {name} value {value}. The categorical mapping was not changed.")
                break
        else:
            if name in inventory.categories and not any(item.startswith("Unknown") for item in issues):
                codes[:, column] = [int(mapping[value]) for value in inventory.categories[name]]
    if issues or not inventory.ok:
        graph = _empty_graph(inventory, int(preprocessing.get("knn_k", DEFAULT_KNN_K)), issues, notes)
        graph.issues = issues
        return graph
    safe = np.where(std < 1e-12, 1.0, std)
    normalized = (inventory.numeric - mean) / safe
    normalized[:, std < 1e-12] = 0.0
    knn_k = int(preprocessing.get("knn_k", DEFAULT_KNN_K))
    sources: list[int] = []
    targets: list[int] = []
    types: list[int] = []
    _add_knn(inventory, knn_k, sources, targets, types)
    _add_group_edges(inventory.controller, 1, sources, targets, types)
    _add_group_edges(inventory.domain, 2, sources, targets, types)
    _add_group_edges(inventory.zone, 3, sources, targets, types)
    edge_index = np.asarray([sources, targets], dtype=np.int64) if sources else np.zeros((2, 0), dtype=np.int64)
    edge_type = np.asarray(types, dtype=np.int64)
    graph = MemoryGraph(
        n=inventory.n,
        knn_k=knn_k,
        numeric=normalized,
        numeric_mean=mean,
        numeric_std=safe,
        category_names=CATEGORICAL_FEATURES,
        category_codes=codes,
        category_cardinalities=cards,
        edge_index=edge_index,
        edge_type=edge_type,
        issues=issues,
        notes=notes,
    )
    graph.issues.extend(validate_graph(graph))
    return graph


def _display_node(inventory: Inventory, index: int) -> dict:
    total_bits = NUMERIC_FEATURES.index("total_bits")
    return {
        "index": index,
        "mem_id": inventory.mem_id[index],
        "mem_type": inventory.categories["mem_type"][index],
        "total_bits": float(inventory.numeric[index, total_bits]),
        "march_ss_time_us": round(float(inventory.duration_us[index]), 3),
        "test_power_mw": round(float(inventory.power_mw[index]), 3),
        "controller_id": inventory.controller[index],
        "power_domain": inventory.domain[index],
        "irdrop_zone": inventory.zone[index],
        "x_mm": round(float(inventory.x_mm[index]), 4),
        "y_mm": round(float(inventory.y_mm[index]), 4),
    }
