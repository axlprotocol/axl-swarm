"""Mini-Sophon: Lightweight monitor for axl-swarm experiments.
Routes: / (home), /live (feed), /experiment/<id> (replay), /experiment/<id>/graph (D3)
"""
import os, json, glob, re, time

try:
    from flask import Flask, jsonify, request, Response
except ImportError:
    Flask = None

STATIC_DIR = os.path.join(os.path.dirname(__file__), '..', 'static')

def _read_static(filename, replacements=None):
    """Read a static HTML file and apply optional placeholder replacements."""
    path = os.path.join(STATIC_DIR, filename)
    with open(path) as f:
        html = f.read()
    if replacements:
        for key, val in replacements.items():
            html = html.replace(key, val)
    return html

def start_server(port=9000, exp_base=None):
    if Flask is None:
        print("Flask not installed. Run: pip install flask"); return
    app = Flask(__name__)
    exp_base = exp_base or os.environ.get("AXL_SWARM_EXPERIMENTS", "experiments")

    def _load_exp(exp_dir):
        """Load experiment from results.json or swarm.db."""
        rp = os.path.join(exp_base, exp_dir, "results.json")
        if os.path.exists(rp):
            with open(rp) as f: return json.load(f)
        # Also check BG-007 style full_data files
        for fp in glob.glob(os.path.join(exp_base, "*.json")):
            with open(fp) as f: return json.load(f)
        return None

    def _list_experiments():
        exps = []
        # Directory-based experiments
        for d in sorted(glob.glob(os.path.join(exp_base, "*/results.json"))):
            try:
                with open(d) as f: data = json.load(f)
                name = os.path.basename(os.path.dirname(d))
                exps.append({"id": name, "data": data})
            except: pass
        # JSON file experiments (BG-007 style)
        for fp in sorted(glob.glob(os.path.join(exp_base, "exp_*_full_data.json"))):
            try:
                with open(fp) as f: data = json.load(f)
                name = os.path.basename(fp).replace("_full_data.json", "")
                exps.append({"id": name, "data": data})
            except: pass
        return exps

    # ═══ ROUTE: HOME ═══
    @app.route("/")
    def home():
        return _read_static('home.html')

    # ═══ ROUTE: LIVE FEED ═══
    @app.route("/live")
    def live():
        return _read_static('live.html')

    # ═══ ROUTE: EXPERIMENT REPLAY ═══
    @app.route("/experiment/<path:exp_id>")
    def experiment(exp_id):
        return _read_static('replay.html', {'__EXP_ID__': exp_id})

    # ═══ ROUTE: INTERACTION GRAPH ═══
    @app.route("/experiment/<path:exp_id>/graph")
    def graph(exp_id):
        return _read_static('graph.html', {'__EXP_ID__': exp_id})

    # ═══ API ROUTES ═══
    @app.route("/api/experiments")
    def api_experiments():
        exps = _list_experiments()
        result = []
        for e in exps:
            d = e["data"]
            eng = d.get("english", {})
            axl = d.get("axl", {})
            ep = eng.get("posts", []) if isinstance(eng.get("posts"), list) else []
            ap = axl.get("posts", []) if isinstance(axl.get("posts"), list) else []
            ec = eng.get("comments", []) if isinstance(eng.get("comments"), list) else []
            ac = axl.get("comments", []) if isinstance(axl.get("comments"), list) else []
            eng_chars = sum(len(p.get("content","")) for p in ep+ec)
            axl_chars = sum(len(p.get("content","")) for p in ap+ac)
            result.append({
                "id": e["id"],
                "question": d.get("seed", d.get("experiment", "")),
                "english": {"posts": len(ep), "comments": len(ec), "chars": eng_chars},
                "axl": {"posts": len(ap), "comments": len(ac), "chars": axl_chars},
                "compression": round(eng_chars / max(axl_chars, 1), 2),
            })
        return jsonify(result)

    @app.route("/api/experiment/<path:exp_id>/slim")
    def api_experiment_slim(exp_id):
        """Slim version — posts + comments + users only, no traces."""
        exps = _list_experiments()
        for e in exps:
            if e["id"] == exp_id:
                d = e["data"]
                slim = {"seed": d.get("seed", d.get("experiment", ""))}
                for side in ["english", "axl"]:
                    sd = d.get(side, {})
                    slim[side] = {
                        "posts": sd.get("posts", []),
                        "comments": sd.get("comments", []),
                        "users": sd.get("users", []),
                    }
                return jsonify(slim)
        return jsonify({"error": "not found"}), 404

    @app.route("/api/experiment/<path:exp_id>")
    def api_experiment(exp_id):
        exps = _list_experiments()
        for e in exps:
            if e["id"] == exp_id:
                return jsonify(e["data"])
        return jsonify({"error": "not found"}), 404

    @app.route("/api/experiment/<path:exp_id>/interactions")
    def api_interactions(exp_id):
        """Build interaction graph edges from AXL packets."""
        exps = _list_experiments()
        data = None
        for e in exps:
            if e["id"] == exp_id: data = e["data"]; break
        if not data: return jsonify({"error": "not found"}), 404

        edges = []
        agents = {}
        # Build handle→id mapping from users table
        handle_to_id = {}
        for side in ["english", "axl"]:
            sd = data.get(side, {})
            for u in sd.get("users", []):
                uid = str(u.get("user_id", ""))
                name = u.get("name", "")
                agents.setdefault(uid, {"id": uid, "name": name, "posts": 0, "comments": 0, "side": side})
                # Map various handle forms to this ID
                handle_to_id[name] = uid
                handle_to_id[name.lower()] = uid
                # Also map partial names (e.g. "drsantos" from "drsantos_586")
                base = re.sub(r'_\d+$', '', name)
                handle_to_id[base] = uid
                handle_to_id[base.lower()] = uid

        for side in ["english", "axl"]:
            sd = data.get(side, {})
            posts = sd.get("posts", [])
            comments = sd.get("comments", [])
            # Map post_id → author
            post_author = {}
            for p in posts:
                pid = p.get("post_id", p.get("id"))
                aid = str(p.get("user_id", p.get("agent_id", "?")))
                post_author[pid] = aid
                agents.setdefault(aid, {"id": aid, "name": "", "posts": 0, "comments": 0, "side": side})
                agents[aid]["posts"] += 1

            for c in comments:
                aid = str(c.get("user_id", c.get("agent_id", "?")))
                agents.setdefault(aid, {"id": aid, "name": "", "posts": 0, "comments": 0, "side": side})
                agents[aid]["comments"] += 1
                content = c.get("content", "")
                # AXL RE: references
                for m in re.findall(r'RE:([\w_]+)', content):
                    target = handle_to_id.get(m, handle_to_id.get(m.lower(), None))
                    if target and target != aid:
                        edges.append({"source": aid, "target": target, "type": _detect_op(content), "side": side})
                # Comment → post author
                pid = c.get("post_id")
                if pid and pid in post_author:
                    target = post_author[pid]
                    if target != aid:
                        edges.append({"source": aid, "target": target, "type": _detect_op(content) if "\u03c0:" in content else "comment", "side": side})

        # Add labels to agents
        for aid, a in agents.items():
            if not a.get("name"):
                for side in ["english", "axl"]:
                    for u in data.get(side, {}).get("users", []):
                        if str(u.get("user_id")) == aid:
                            a["name"] = u.get("name", "")
                            break

        return jsonify({"agents": list(agents.values()), "edges": edges})

    def _detect_op(content):
        for op in ["CON", "MRG", "YLD", "SEK", "PRD", "INF", "OBS"]:
            if f"|{op}." in content: return op
        return "UNK"

    print(f"\n  Mini-Sophon → http://localhost:{port}\n")
    app.run(host="0.0.0.0", port=port, debug=False)
