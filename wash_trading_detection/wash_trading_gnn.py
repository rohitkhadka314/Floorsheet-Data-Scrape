"""
Circular / Wash Trading Detection via Graph Neural Networks
===========================================================
CONCEPTS:
  - Wash Trading  : A <-> B  (reciprocal high-volume trades, artificial volume)
  - Circular Trade: A -> B -> C -> A  (ring of traders inflating prices)

PIPELINE:
  1. Build directed weighted graph  G = (traders, transactions)
  2. Extract structural node features (volumes, reciprocity, cycle membership)
  3. GNN message-passing: aggregate neighbor embeddings (2 rounds)
  4. Random Forest classifier on GNN embeddings
  5. Visualize flagged traders and suspicious edges
"""

import random
import warnings
import numpy as np
import networkx as nx
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from collections import defaultdict
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import classification_report

warnings.filterwarnings("ignore")

# ── 1. Synthetic Data ─────────────────────────────────────────────

def build_graph(n_legit=40, n_wash=4, n_rings=3, seed=42):
    rng = random.Random(seed)
    np.random.seed(seed)
    G, labels = nx.DiGraph(), {}

    legit = [f"T{i:02d}" for i in range(n_legit)]
    for n in legit: G.add_node(n); labels[n] = 0

    # Sparse legitimate trades
    for _ in range(n_legit * 3):
        a, b = rng.sample(legit, 2)
        w = rng.randint(100, 5000)
        if G.has_edge(a, b): G[a][b]["w"] += w
        else: G.add_edge(a, b, w=w, t=1)

    # Wash trading pairs (high-volume reciprocal)
    for i in range(n_wash):
        a, b = f"W{i}a", f"W{i}b"
        for n in (a, b): G.add_node(n); labels[n] = 1
        for _ in range(rng.randint(8, 15)):
            vol = rng.randint(10000, 50000)
            for s, d in [(a,b),(b,a)]:
                if G.has_edge(s,d): G[s][d]["w"] += vol
                else: G.add_edge(s, d, w=vol, t=1)

    # Circular rings  A->B->C->A
    rings = []
    for i in range(n_rings):
        k = rng.randint(3, 5)
        ring = [f"R{i}_{j}" for j in range(k)]
        rings.append(ring)
        for n in ring: G.add_node(n); labels[n] = 1
        for idx in range(k):
            s, d = ring[idx], ring[(idx+1)%k]
            vol = rng.randint(20000, 80000)
            for _ in range(rng.randint(5, 10)):
                if G.has_edge(s,d): G[s][d]["w"] += vol
                else: G.add_edge(s, d, w=vol, t=1)
        # Camouflage: connect to legit traders
        for n in ring:
            G.add_edge(n, rng.choice(legit), w=rng.randint(500,3000), t=1)

    print(f"Graph: {G.number_of_nodes()} nodes, {G.number_of_edges()} edges")
    return G, labels, rings


# ── 2. Feature Extraction ─────────────────────────────────────────

def extract_features(G):
    # Detect short cycles (len <= 5) per node
    cycle_counts = defaultdict(int)
    for cyc in nx.simple_cycles(G):
        if len(cyc) <= 5:
            for n in cyc: cycle_counts[n] += 1

    feats = {}
    for v in G.nodes():
        in_e  = list(G.in_edges(v,  data=True))
        out_e = list(G.out_edges(v, data=True))
        in_v  = sum(d.get("w",0) for _,_,d in in_e)
        out_v = sum(d.get("w",0) for _,_,d in out_e)
        in_n  = {u for u,_,_ in in_e}
        out_n = {w for _,w,_ in out_e}
        recip = len(in_n & out_n) / (len(out_n) + 1)
        vol_imb = abs(in_v - out_v) / (in_v + out_v + 1)
        nbrs  = list(G.predecessors(v)) + list(G.successors(v))
        nbr_deg = np.mean([G.degree(n) for n in nbrs]) if nbrs else 0
        feats[v] = np.array([
            len(in_e), len(out_e), len(out_e)/(len(in_e)+1),
            in_v, out_v, vol_imb, recip,
            in_v/(len(in_e)+1), out_v/(len(out_e)+1),
            cycle_counts.get(v, 0), nbr_deg
        ], dtype=float)
    return feats

FEAT_NAMES = [
    "in_degree","out_degree","deg_ratio",
    "in_volume","out_volume","vol_imbalance","reciprocity",
    "avg_in_weight","avg_out_weight","cycle_count","neighbor_deg"
]


# ── 3. GNN Message Passing ────────────────────────────────────────

def message_passing(G, feats, rounds=2):
    """Mean-aggregate neighbor features for `rounds` hops."""
    H = {n: feats[n].copy() for n in G.nodes()}
    for _ in range(rounds):
        H_new = {}
        for v in G.nodes():
            nbrs = list(G.predecessors(v)) + list(G.successors(v))
            agg  = np.mean([H[u] for u in nbrs], axis=0) if nbrs else np.zeros_like(H[v])
            H_new[v] = (H[v] + agg) / 2.0   # simple mean-pool
        H = H_new
    return H


# ── 4. Classifier ─────────────────────────────────────────────────

def train(H, labels):
    nodes = list(H.keys())
    X = np.array([H[n] for n in nodes])
    y = np.array([labels[n] for n in nodes])

    rng = np.random.RandomState(0)
    idx = rng.permutation(len(nodes))
    split = int(0.7 * len(idx))
    tr, te = idx[:split], idx[split:]

    sc = StandardScaler()
    clf = RandomForestClassifier(200, max_depth=8, random_state=42)
    clf.fit(sc.fit_transform(X[tr]), y[tr])

    y_pred = clf.predict(sc.transform(X[te]))
    print("\n── Classification Report ──────────────────────────────")
    print(classification_report(y[te], y_pred, target_names=["Clean","Suspicious"]))

    preds = {nodes[i]: (int(clf.predict(sc.transform(X[i:i+1]))[0]),
                        float(clf.predict_proba(sc.transform(X[i:i+1]))[0,1]))
             for i in range(len(nodes))}
    return preds, clf.feature_importances_


# ── 5. Visualisation ──────────────────────────────────────────────

def visualize(G, labels, preds, rings, importances):
    BG   = "#0d1117"; CLEAN = "#4ade80"; SUS = "#f87171"
    RING = "#fbbf24"; WASH  = "#a78bfa"; EDGE = "#1e293b"

    fig, axes = plt.subplots(1, 3, figsize=(20, 8), facecolor=BG)
    fig.suptitle("Circular & Wash Trading Detection — GNN Pipeline",
                 color="white", fontsize=15, fontweight="bold", y=1.01)

    # ── Panel 1: Trading network ──────────────────────────────────
    ax = axes[0]; ax.set_facecolor(BG); ax.axis("off")
    ax.set_title("Trading Network  (GNN predictions)", color="#94a3b8", fontsize=11)

    pos = nx.spring_layout(G, k=1.8, seed=42, iterations=60)

    ring_edges = set()
    for ring in rings:
        for i in range(len(ring)):
            ring_edges.add((ring[i], ring[(i+1)%len(ring)]))

    wash_edges  = {(u,v) for u,v in G.edges() if u[0]=="W" and v[0]=="W"}
    other_edges = [(u,v) for u,v in G.edges() if (u,v) not in ring_edges|(wash_edges)]

    kw = dict(ax=ax, arrows=True, arrowsize=10, connectionstyle="arc3,rad=0.12")
    nx.draw_networkx_edges(G, pos, edgelist=other_edges,
        edge_color=EDGE, width=0.8, alpha=0.5, **kw)
    nx.draw_networkx_edges(G, pos, edgelist=list(wash_edges),
        edge_color=WASH, width=2.2, alpha=0.9, **kw)
    nx.draw_networkx_edges(G, pos, edgelist=list(ring_edges),
        edge_color=RING, width=2.5, alpha=0.95, **kw)

    colors = [SUS if preds[n][0]==1 else CLEAN for n in G.nodes()]
    sizes  = [200 + 500*preds[n][1] if preds[n][0]==1 else 80 for n in G.nodes()]
    nx.draw_networkx_nodes(G, pos, node_color=colors, node_size=sizes, alpha=0.9, ax=ax)
    sus_lbl = {n: n for n in G.nodes() if preds[n][0]==1}
    nx.draw_networkx_labels(G, pos, sus_lbl, font_size=5.5, font_color="white", ax=ax)

    ax.legend(handles=[
        mpatches.Patch(color=CLEAN, label="Clean"),
        mpatches.Patch(color=SUS,   label="Flagged suspicious"),
        mpatches.Patch(color=RING,  label="Ring edge"),
        mpatches.Patch(color=WASH,  label="Wash-trade edge"),
    ], facecolor="#1e293b", labelcolor="white", fontsize=8, loc="lower left")

    # ── Panel 2: Feature importance ───────────────────────────────
    ax = axes[1]; ax.set_facecolor("#1e293b")
    ax.set_title("Feature Importances", color="#94a3b8", fontsize=11)
    si = np.argsort(importances)
    colors_fi = plt.cm.plasma(np.linspace(0.3, 0.95, len(FEAT_NAMES)))
    ax.barh(np.array(FEAT_NAMES)[si], importances[si], color=colors_fi[si])
    ax.tick_params(colors="#94a3b8", labelsize=8)
    ax.set_xlabel("Importance", color="#94a3b8")
    ax.spines[:].set_color("#334155")

    # ── Panel 3: Suspicion score distribution ────────────────────
    ax = axes[2]; ax.set_facecolor("#1e293b")
    ax.set_title("Suspicion Score Distribution", color="#94a3b8", fontsize=11)
    p_clean = [preds[n][1] for n in G.nodes() if labels[n]==0]
    p_sus   = [preds[n][1] for n in G.nodes() if labels[n]==1]
    ax.hist(p_clean, bins=15, alpha=0.75, color=CLEAN, label="True Clean",  density=True)
    ax.hist(p_sus,   bins=15, alpha=0.75, color=SUS,   label="True Suspicious", density=True)
    ax.axvline(0.5, color=RING, linestyle="--", lw=1.5, label="Threshold 0.5")
    ax.set_xlabel("P(suspicious)", color="#94a3b8")
    ax.set_ylabel("Density",       color="#94a3b8")
    ax.tick_params(colors="#94a3b8", labelsize=8)
    ax.legend(facecolor="#0d1117", labelcolor="white", fontsize=8)
    ax.spines[:].set_color("#334155")

    plt.tight_layout()
    plt.savefig("wash_trading_result.png", dpi=150,
                bbox_inches="tight", facecolor=BG)
    print("Saved → wash_trading_result.png")
    plt.show()


# ── Main ──────────────────────────────────────────────────────────

def main():
    print("=" * 55)
    print("  GNN-based Circular / Wash Trading Detector")
    print("=" * 55)

    G, labels, rings = build_graph()

    print("\n[1] Extracting structural node features...")
    feats = extract_features(G)

    print("[2] Running GNN message passing (2 rounds)...")
    embeddings = message_passing(G, feats, rounds=2)

    print("[3] Training Random Forest on GNN embeddings...")
    preds, importances = train(embeddings, labels)

    print("\n── Flagged Traders ────────────────────────────────────")
    flagged = sorted([(n, p) for n,(c,p) in preds.items() if c==1], key=lambda x:-x[1])
    for n, p in flagged:
        tag = "TRUE POS ✓" if labels[n]==1 else "FALSE POS ✗"
        print(f"  {n:<10}  score={p:.3f}  [{tag}]")

    print("\n[4] Generating visualisation...")
    visualize(G, labels, preds, rings, importances)


if __name__ == "__main__":
    main()
