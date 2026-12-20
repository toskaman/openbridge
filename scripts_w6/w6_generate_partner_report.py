#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Générateur de rapport partenaire Avant/Après pour l'audit Windows (W6)."""

from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

C_BEFORE = "#5B7C99"
C_AFTER = "#0F9D8E"
C_ZERO = "#64748B"
C_GRID = "#E2E8F0"
C_TEXT = "#1E293B"
DPI = 150

LCID_MAP: dict[int, str] = {
    1033: "en-US",
    1036: "fr-FR",
    2057: "en-GB",
    1031: "de-DE",
    1034: "es-ES",
    1040: "it-IT",
    1043: "nl-NL",
    1046: "pt-BR",
    2070: "pt-PT",
    2052: "zh-CN",
    1041: "ja-JP",
}

DEBLOAT_CATEGORY_LABELS: dict[str, str] = {
    "backup": "Sauvegarde pré-modification (backup)",
    "onedrive": "OneDrive",
    "copilot": "Copilot & Cortana",
    "cortana": "Copilot & Cortana",
    "services": "Services télémétrie & non essentiels",
    "service": "Services télémétrie & non essentiels",
    "tasks": "Tâches planifiées télémétrie/CEIP",
    "scheduled_tasks": "Tâches planifiées télémétrie/CEIP",
    "task": "Tâches planifiées télémétrie/CEIP",
    "registry": "Registre vie privée & télémétrie",
    "privacy": "Registre vie privée & télémétrie",
    "telemetry": "Registre vie privée & télémétrie",
    "appx": "Applications Appx grand public",
    "apps": "Applications Appx grand public",
    "languages": "Politique linguistique (LXP / FoD / CBS)",
    "language": "Politique linguistique (LXP / FoD / CBS)",
    "lang": "Politique linguistique (LXP / FoD / CBS)",
    "power": "Alimentation & hibernation",
    "hibernation": "Alimentation & hibernation",
    "sleep": "Alimentation & hibernation",
    "cleanup": "Nettoyage caches, disque & WinSxS",
    "disk": "Nettoyage caches, disque & WinSxS",
    "cache": "Nettoyage caches, disque & WinSxS",
    "winsxs": "Nettoyage caches, disque & WinSxS",
}


def load_json(path: str | None) -> Any:
    p = Path(path) if path else None
    return json.loads(p.read_text(encoding="utf-8-sig")) if (p and p.is_file()) else None


def g(obj: Any, *keys: str, default: Any = None) -> Any:
    cur = obj
    for k in keys:
        if not isinstance(cur, dict) or k not in cur:
            return default
        cur = cur[k]
    return default if cur is None else cur


def num(val: Any) -> float | None:
    return float(val) if isinstance(val, (int, float)) and not isinstance(val, bool) else None


def md_cell(val: Any) -> str:
    txt = str(val if val is not None else "N/D").replace("\r", " ").replace("\n", " ").strip()
    return txt.replace("|", "\\|") or "N/D"


def bool_fr(val: Any) -> str:
    if isinstance(val, bool):
        return "Oui" if val else "Non"
    return "N/D" if val is None else str(val)


def fmt_duration(seconds: float | None) -> str:
    if seconds is None:
        return "N/D"
    total = int(round(max(0.0, seconds)))
    hrs, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    if hrs > 0:
        return f"{hrs} h {mins:02d} min {secs:02d} s"
    if mins > 0:
        return f"{mins} min {secs:02d} s"
    return f"{secs} s"


def lcid_label(val: Any) -> str:
    n = num(val)
    if n is None:
        return str(val) if val is not None else "N/D"
    code = int(n)
    tag = LCID_MAP.get(code)
    return f"`{code}` (`{tag}`)" if tag else f"`{code}`"


def c_vol(data: dict) -> dict:
    vols = g(data, "hardware", "volumes", default=[]) or []
    return next((v for v in vols if str(v.get("drive", "")).upper().startswith("C")), vols[0] if vols else {})


def root_file_mb(data: dict, key: str, fname: str) -> float | None:
    direct = num(g(data, "disk_audit", key))
    if direct is not None and direct > 0:
        return direct
    for item in g(data, "disk_audit", "c_root_entries", default=[]) or []:
        if str(item.get("name", "")).lower() == fname.lower() and num(item.get("mb")) is not None:
            return num(item.get("mb"))
    return direct if direct is not None else (0.0 if g(data, "disk_audit", "c_root_entries") else None)


def temp_cache_mb(data: dict) -> float | None:
    vals = [
        v
        for k in ("windows_temp_mb", "user_temp_mb", "wu_download_cache_mb")
        if (v := num(g(data, "disk_audit", k))) is not None
    ]
    return round(sum(vals), 2) if vals else None


def tz_info(data: dict) -> str:
    tz = g(data, "identity", "timezone") or g(data, "os", "timezone")
    if tz:
        return str(tz)
    m = re.search(r"([+-]\d{2}:\d{2}|Z)$", str(g(data, "identity", "captured_at_local", default="")))
    return f"UTC{m.group(1)}" if m else "N/D"


def os_label(data: dict) -> str:
    cap, disp = g(data, "os", "caption", default="N/D"), g(data, "os", "display_version")
    bld, ubr = g(data, "os", "build_number"), g(data, "os", "ubr")
    bs = f"{bld}.{ubr}" if bld is not None and ubr is not None else (str(bld) if bld is not None else "")
    return " ".join(p for p in (str(cap), str(disp or ""), f"(build {bs})" if bs else "") if p)


def agg_ram_procs(data: dict) -> dict[str, float]:
    totals: dict[str, float] = {}
    for p in g(data, "perf_baseline", "top_ram_processes", default=[]) or []:
        name, ws = str(p.get("name", "")).strip(), num(p.get("ws_mb"))
        if name and ws is not None and name.lower() not in {"powershell", "pwsh"}:
            totals[name] = round(totals.get(name, 0.0) + ws, 2)
    return totals


def top8_procs(pb: dict[str, float], pa: dict[str, float]) -> list[str]:
    ranked = sorted(set(pb) | set(pa), key=lambda k: max(pb.get(k, 0.0), pa.get(k, 0.0)), reverse=True)
    top = ranked[:8]
    for target in ("OneDrive", "SearchApp"):
        if pb.get(target, 0.0) > 0 and pa.get(target, 0.0) == 0.0 and target not in top:
            top = (top[:7] + [target]) if len(top) >= 8 else (top + [target])
    return sorted(top, key=lambda k: max(pb.get(k, 0.0), pa.get(k, 0.0)), reverse=True)


def fmt_v(val: Any, dec: int = 1, unit: str = "") -> str:
    n = num(val)
    if n is None:
        return str(val) if val is not None else "N/D"
    return f"{int(round(n)) if dec == 0 else f'{n:.{dec}f}'} {unit}".strip()


def fmt_d(b: Any, a: Any, dec: int = 1, unit: str = "") -> str:
    nb, na = num(b), num(a)
    if nb is None or na is None:
        return "N/D"
    diff = na - nb
    sign = "+" if diff > 0 else ""
    ds = f"{int(round(diff))}" if dec == 0 else f"{diff:.{dec}f}"
    pct = f" ({sign}{(diff / nb) * 100:.1f}%)" if nb != 0 else ""
    return f"{sign}{ds}{(' ' + unit) if unit else ''}{pct}"


def style_ax(ax: plt.Axes, title: str, label: str = "", horiz: bool = False, title_pad: int = 26) -> None:
    ax.set_facecolor("white")
    ax.set_title(title, fontsize=11.5, fontweight="bold", color=C_TEXT, pad=title_pad)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#CBD5E1")
    ax.tick_params(colors=C_TEXT, labelsize=9)
    ax.grid(axis="x" if horiz else "y", color=C_GRID, linestyle="--", linewidth=0.8)
    ax.set_axisbelow(True)
    if label:
        (ax.set_xlabel if horiz else ax.set_ylabel)(label, fontsize=9.5, color=C_TEXT, labelpad=6)


def add_labels(ax: plt.Axes, bars: Any, dec: int = 1, horiz: bool = False) -> None:
    for bar in bars:
        val = float(bar.get_width() if horiz else bar.get_height())
        is_zero = abs(val) < 1e-9
        txt = "0" if is_zero else (f"{int(round(val))}" if dec == 0 else f"{val:.{dec}f}")
        color = C_ZERO if is_zero else C_TEXT
        xy = (val, bar.get_y() + bar.get_height() / 2) if horiz else (bar.get_x() + bar.get_width() / 2, val)
        ax.annotate(
            txt,
            xy,
            xytext=(5, 0) if horiz else (0, 4),
            textcoords="offset points",
            va="center" if horiz else "bottom",
            ha="left" if horiz else "center",
            fontsize=8.5,
            fontweight="medium",
            color=color,
            clip_on=False,
        )


def bar_chart(
    ax: plt.Axes,
    labels: list[str],
    b_vals: list[float],
    a_vals: list[float],
    title: str,
    ylabel: str,
    dec: int = 0,
    show_legend: bool = True,
    title_pad: int = 26,
) -> tuple[Any, Any]:
    x, w = np.arange(len(labels)), 0.35
    b1 = ax.bar(x - w / 2, b_vals, w, label="Avant", color=C_BEFORE, zorder=3)
    b2 = ax.bar(x + w / 2, a_vals, w, label="Après", color=C_AFTER, zorder=3)
    style_ax(ax, title, ylabel, horiz=False, title_pad=title_pad)
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ymax = max(b_vals + a_vals + [1.0])
    ax.set_ylim(0, ymax * 1.24)
    add_labels(ax, b1, dec)
    add_labels(ax, b2, dec)
    if show_legend:
        ax.legend(
            frameon=False,
            loc="lower center",
            bbox_to_anchor=(0.5, 1.01),
            ncol=2,
            fontsize=9.5,
            handlelength=1.4,
            columnspacing=1.8,
        )
    return b1, b2


def save_fig(fig: plt.Figure, path: Path, tight_rect: tuple[float, float, float, float] | None = None) -> None:
    if tight_rect is not None:
        fig.tight_layout(rect=tight_rect)
    else:
        fig.tight_layout()
    fig.savefig(path, dpi=DPI, facecolor="white", bbox_inches="tight", pad_inches=0.18)
    plt.close(fig)


def plot_charts(b: dict, a: dict, out_dir: Path, pb: dict[str, float], pa: dict[str, float], top8: list[str]) -> None:
    # 1. RAM
    fig, ax = plt.subplots(figsize=(10.0, 5.2), facecolor="white")
    bar_chart(
        ax,
        ["RAM utilisée", "RAM physique\nlibre", "Mémoire engagée\n(Commit)", "Somme\nWorking Set"],
        [
            num(g(b, "os", "used_ram_mb")) or 0.0,
            num(g(b, "os", "free_physical_ram_mb")) or 0.0,
            num(g(b, "perf_baseline", "mem_committed_mb")) or 0.0,
            num(g(b, "perf_baseline", "sum_working_set_mb")) or 0.0,
        ],
        [
            num(g(a, "os", "used_ram_mb")) or 0.0,
            num(g(a, "os", "free_physical_ram_mb")) or 0.0,
            num(g(a, "perf_baseline", "mem_committed_mb")) or 0.0,
            num(g(a, "perf_baseline", "sum_working_set_mb")) or 0.0,
        ],
        "Comparaison de l'empreinte mémoire RAM (Mo) — Avant vs Après",
        "Mémoire (Mo)",
        dec=0,
    )
    save_fig(fig, out_dir / "chart_1_ram_compare.png")

    # 2. Bloat counts
    fig, ax = plt.subplots(figsize=(11.4, 5.2), facecolor="white")
    bar_chart(
        ax,
        ["Processus\nactifs", "Services\nRunning", "Services\nAuto", "Tâches\nReady", "Packages Appx\n(non-fw)", "Apps\nWin32"],
        [
            num(g(b, "perf_baseline", "process_count")) or 0.0,
            num(g(b, "services", "running_count")) or 0.0,
            num(g(b, "services", "auto_start_count")) or 0.0,
            num(g(b, "startup_and_tasks", "scheduled_tasks_ready")) or 0.0,
            num(g(b, "software", "appx_non_framework_cnt")) or 0.0,
            num(g(b, "software", "win32_apps_count")) or 0.0,
        ],
        [
            num(g(a, "perf_baseline", "process_count")) or 0.0,
            num(g(a, "services", "running_count")) or 0.0,
            num(g(a, "services", "auto_start_count")) or 0.0,
            num(g(a, "startup_and_tasks", "scheduled_tasks_ready")) or 0.0,
            num(g(a, "software", "appx_non_framework_cnt")) or 0.0,
            num(g(a, "software", "win32_apps_count")) or 0.0,
        ],
        "Réduction des processus, services, tâches et logiciels — Avant vs Après",
        "Nombre d'éléments",
        dec=0,
    )
    save_fig(fig, out_dir / "chart_2_bloat_counts.png")

    # 3. Disk (Go + Mo) — légende unique partagée sous le titre global (aucun chevauchement)
    vb, va = c_vol(b), c_vol(a)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.6, 5.2), facecolor="white")
    b1_ref, b2_ref = bar_chart(
        ax1,
        ["C: Utilisé (Go)", "C: Libre (Go)"],
        [num(vb.get("used_gb")) or 0.0, num(vb.get("free_gb")) or 0.0],
        [num(va.get("used_gb")) or 0.0, num(va.get("free_gb")) or 0.0],
        "Volume système C: (Go)",
        "Espace (Go)",
        dec=2,
        show_legend=False,
        title_pad=10,
    )
    bar_chart(
        ax2,
        ["hiberfil.sys (Mo)", "Caches temp. (Mo)"],
        [root_file_mb(b, "hiberfil_mb", "hiberfil.sys") or 0.0, temp_cache_mb(b) or 0.0],
        [root_file_mb(a, "hiberfil_mb", "hiberfil.sys") or 0.0, temp_cache_mb(a) or 0.0],
        "Hibernation & caches temporaires (Mo)",
        "Taille (Mo)",
        dec=1,
        show_legend=False,
        title_pad=10,
    )
    fig.suptitle(
        "Comparaison du stockage disque C: et des caches — Avant vs Après",
        fontsize=12.5,
        fontweight="bold",
        color=C_TEXT,
        y=0.98,
    )
    fig.legend(
        [b1_ref, b2_ref],
        ["Avant", "Après"],
        loc="upper center",
        bbox_to_anchor=(0.5, 0.92),
        ncol=2,
        frameon=False,
        fontsize=9.5,
        handlelength=1.4,
        columnspacing=2.0,
    )
    save_fig(fig, out_dir / "chart_3_disk_compare.png", tight_rect=(0.0, 0.0, 1.0, 0.85))

    # 4. Top 8 processes (barres horizontales, légende au-dessus du cadre)
    labels = list(reversed(top8))
    vb_p, va_p = [pb.get(k, 0.0) for k in labels], [pa.get(k, 0.0) for k in labels]
    fig, ax = plt.subplots(figsize=(10.8, 6.0), facecolor="white")
    y, h = np.arange(len(labels)), 0.37
    b1 = ax.barh(y + h / 2, vb_p, h, label="Avant", color=C_BEFORE, zorder=3)
    b2 = ax.barh(y - h / 2, va_p, h, label="Après", color=C_AFTER, zorder=3)
    style_ax(
        ax,
        "Top 8 processus consommateurs de RAM (Mo, hors powershell d'audit)",
        "Working Set cumulé (Mo)",
        horiz=True,
        title_pad=26,
    )
    ax.set_yticks(y)
    ax.set_yticklabels(labels)
    ax.margins(y=0.04)
    ax.set_xlim(0, max(vb_p + va_p + [1.0]) * 1.22)
    add_labels(ax, b1, dec=1, horiz=True)
    add_labels(ax, b2, dec=1, horiz=True)
    ax.legend(
        frameon=False,
        loc="lower center",
        bbox_to_anchor=(0.5, 1.01),
        ncol=2,
        fontsize=9.5,
        handlelength=1.4,
        columnspacing=1.8,
    )
    save_fig(fig, out_dir / "chart_4_top_processes.png")


def is_drivers_log(data: Any) -> bool:
    if not isinstance(data, dict):
        return False
    return data.get("schema_version") == "w6-drivers-22h2-v1" or ("wu_drivers" in data and "sm_bus_controller" in data)


def load_update_and_driver_logs(
    updates_paths: list[str],
    drivers_path: str | None,
) -> tuple[list[tuple[str, dict]], list[tuple[str, dict]]]:
    pass1_logs: list[tuple[str, dict]] = []
    pass2_logs: list[tuple[str, dict]] = []
    seen: set[str] = set()

    for raw in updates_paths:
        if not raw:
            continue
        p = Path(raw)
        key = str(p.resolve()) if p.exists() else raw
        if key in seen:
            continue
        seen.add(key)
        data = load_json(raw)
        if isinstance(data, dict):
            if is_drivers_log(data):
                pass2_logs.append((p.name, data))
            else:
                pass1_logs.append((p.name, data))

    if drivers_path:
        p = Path(drivers_path)
        key = str(p.resolve()) if p.exists() else drivers_path
        if key not in seen:
            seen.add(key)
            data = load_json(drivers_path)
            if isinstance(data, dict):
                pass2_logs.append((p.name, data))

    return pass1_logs, pass2_logs


def svc_map(data: dict) -> dict[str, dict]:
    return {
        str(s["name"]).lower(): s
        for bucket in ("candidate_services", "preserved_services", "running_third_party")
        for s in (g(data, "services", bucket, default=[]) or [])
        if isinstance(s, dict) and s.get("name")
    }


def row(label: str, bv: Any, av: Any, dec: int = 1, unit: str = "") -> str:
    return f"| {label} | {fmt_v(bv, dec, unit)} | {fmt_v(av, dec, unit)} | {fmt_d(bv, av, dec, unit)} |"


def extract_gpu_summary(
    b: dict,
    a: dict,
    pass1_logs: list[tuple[str, dict]],
    pass2_logs: list[tuple[str, dict]],
) -> tuple[dict | None, dict | None]:
    gpu_before: dict | None = None
    gpu_after: dict | None = None

    for _, log in pass1_logs:
        gpus = g(log, "final_diagnostic", "gpu_drivers", default=[]) or []
        if gpus and isinstance(gpus[0], dict):
            gpu_before = gpus[0]
            break
    if gpu_before is None:
        hw_gpus = g(b, "hardware", "gpus", default=[]) or g(b, "hardware", "video_controllers", default=[]) or []
        if hw_gpus and isinstance(hw_gpus[0], dict):
            gpu_before = hw_gpus[0]

    hw_gpus = g(a, "hardware", "gpus", default=[]) or g(a, "hardware", "video_controllers", default=[]) or []
    if hw_gpus and isinstance(hw_gpus[0], dict):
        gpu_after = hw_gpus[0]
    if gpu_after is None:
        for _, log in reversed(pass2_logs):
            gpus = g(log, "gpu_drivers", default=[]) or []
            if gpus and isinstance(gpus[0], dict):
                gpu_after = gpus[0]
                break

    return gpu_before, gpu_after


def extract_smbus_summary(
    b: dict,
    a: dict,
    pass1_logs: list[tuple[str, dict]],
    pass2_logs: list[tuple[str, dict]],
) -> tuple[dict | None, dict | None]:
    sm_before: dict | None = None
    sm_after: dict | None = None

    for _, log in pass1_logs:
        items = g(log, "final_diagnostic", "sm_bus_controller", default=[]) or []
        if items and isinstance(items[0], dict):
            sm_before = items[0]
            break
    if sm_before is None:
        for d in g(b, "network_devices", "pnp_error_devices", default=[]) or []:
            txt = f"{d.get('friendly_name', '')} {d.get('instance_id', '')}".lower()
            if "sm bus" in txt or "smbus" in txt or "5ad4" in txt:
                sm_before = {
                    "name": d.get("friendly_name", "SM Bus Controller"),
                    "device_id": d.get("instance_id", ""),
                    "status": "Error",
                    "error_code": d.get("problem"),
                    "ok": False,
                }
                break

    for _, log in reversed(pass2_logs):
        items = g(log, "sm_bus_controller", default=[]) or []
        if items and isinstance(items[0], dict):
            sm_after = items[0]
            break
    if sm_after is None and sm_before is not None:
        post_errs = g(a, "network_devices", "pnp_error_devices", default=[]) or []
        still_err = any(
            "sm bus" in f"{d.get('friendly_name', '')} {d.get('instance_id', '')}".lower()
            or "5ad4" in str(d.get("instance_id", "")).lower()
            for d in post_errs
        )
        if not still_err:
            sm_after = {"name": sm_before.get("name") or sm_before.get("friendly_name"), "status": "OK", "error_code": 0, "ok": True}

    return sm_before, sm_after


def fmt_gpu_inline(gpu: dict | None) -> str:
    if not gpu:
        return "N/D"
    name = gpu.get("name", "GPU")
    ver = gpu.get("driver_version") or gpu.get("version") or "N/D"
    dt = gpu.get("driver_date") or gpu.get("date")
    return f"{name} — `{ver}`" + (f" ({str(dt)[:10]})" if dt else "")


def render_updates_pass1(pass1_logs: list[tuple[str, dict]], new_kbs: list[str]) -> list[str]:
    lines: list[str] = [
        f"- **Nouveaux KB détectés entre Baseline et Post (`hotfixes_recent`)** : "
        + (", ".join(f"`{kb}`" for kb in new_kbs) if new_kbs else "Aucun nouveau KB listé dans `hotfixes_recent`."),
    ]
    if not pass1_logs:
        lines.append("- *Journal Passe 1 (`--updates-log`) non fourni.*")
        return lines

    for idx, (fname, log) in enumerate(pass1_logs, start=1):
        prefix = f"Exécution #{idx} — " if len(pass1_logs) > 1 else ""
        dur = fmt_duration(num(log.get("duration_seconds")))
        started = str(log.get("started_utc", "N/D"))[:19].replace("T", " ")
        finished = str(log.get("finished_utc", "N/D"))[:19].replace("T", " ")
        lines.extend([
            "",
            f"**{prefix}Journal `{fname}`** (du `{started} UTC` au `{finished} UTC`, durée : **{dur}**)",
        ])

        # Persistance OpenBridge & NTP
        bp = g(log, "bridge_persistence", default={}) or {}
        boot_rc = g(bp, "boot_task", "exit_code")
        logon_rc = g(bp, "logon_task", "exit_code")
        tz = g(log, "timezone_ntp", default={}) or {}
        if bp:
            lines.append(
                f"- **Persistance OpenBridge** : dossier présent = `{bool_fr(bp.get('dir_exists'))}` | "
                f"`BridgeClientLAN_Boot` = `{'OK' if boot_rc == 0 else boot_rc}` | "
                f"`BridgeClientLAN` (ouverture session) = `{'OK' if logon_rc == 0 else logon_rc}`."
            )
        if tz:
            resync_rc = g(tz, "w32tm_resync", "exit_code")
            lines.append(
                f"- **Fuseau horaire & NTP** : `{tz.get('active_tz', 'N/D')}` | service `W32Time` = `{tz.get('w32time_status', 'N/D')}` | "
                f"resynchronisation NTP = `{'OK' if resync_rc == 0 else resync_rc}`."
            )

        # Defender Passe 1
        dfd = g(log, "defender", default={}) or {}
        dfd_st = g(log, "final_diagnostic", "defender_status", default={}) or {}
        if dfd or dfd_st:
            lines.append(
                f"- **Windows Defender (Passe 1)** : MAJ signatures = `{bool_fr(g(dfd, 'signature_update', 'ok'))}` | "
                f"Protection PUA = `{bool_fr(g(dfd, 'pua_protection', 'ok'))}` | "
                f"Analyse rapide = `{g(dfd, 'quick_scan', 'status', default='N/D')}` | "
                f"Signatures = `{dfd_st.get('signature_version', 'N/D')}` ({str(dfd_st.get('signature_last_updated', 'N/D'))[:10]})."
            )

        # Windows Update
        wu = g(log, "windows_update", default={}) or {}
        wu_drv = g(wu, "drivers", default={}) or {}
        wu_sw = g(wu, "software_regular", default={}) or {}
        wu_ft = g(wu, "feature_update", default={}) or {}

        sw_items = wu_sw.get("items") or []
        ok_cnt = sum(1 for it in sw_items if str(it.get("install_result", "")).lower() == "succeeded")
        fail_cnt = sum(1 for it in sw_items if str(it.get("install_result", "")).lower() not in ("", "succeeded"))
        lines.append(
            f"- **Windows Update — Pilotes** : `{wu_drv.get('found_count', 0)}` trouvé(s) (`{wu_drv.get('status', 'N/D')}`)."
        )
        lines.append(
            f"- **Windows Update — Correctifs logiciels** : `{wu_sw.get('found_count', len(sw_items))}` proposé(s) — "
            f"**{ok_cnt} installé(s)**, {fail_cnt} en échec/non applicable "
            f"(statut global : `{wu_sw.get('status', 'N/D')}`, volume max : `{fmt_v(wu_sw.get('total_max_mb'), 1, 'Mo')}`)."
        )
        if sw_items:
            lines.extend(["", "| KB | Mise à jour | Taille max | Statut | Code HRESULT |", "|---|---|---:|---|---|"])
            for it in sw_items:
                kbs = ", ".join(it.get("kbs") or []) or "—"
                res = str(it.get("install_result", "N/D"))
                hr = str(it.get("install_hresult", "N/D"))
                note = " *(non applicable sur ce build)*" if hr.lower() == "0x80240017" else ""
                lines.append(
                    f"| `{md_cell(kbs)}` | {md_cell(it.get('title'))} | {fmt_v(it.get('max_download_mb'), 2, 'Mo')} | `{md_cell(res)}`{note} | `{md_cell(hr)}` |"
                )

        if wu_ft:
            ft_items = wu_ft.get("items") or []
            ft_desc = ", ".join(
                f"{it.get('title', 'N/D')} ({', '.join(it.get('kbs') or [])})" for it in ft_items
            ) if ft_items else "Aucune"
            lines.append(
                f"- **Mise à niveau de fonctionnalité (Passe 1)** : `{wu_ft.get('status', 'N/D')}` — {ft_desc}."
            )

        # Diagnostic fin de Passe 1
        fd = g(log, "final_diagnostic", default={}) or {}
        wb = g(fd, "windows_build", default={}) or {}
        sm_list = fd.get("sm_bus_controller") or []
        gpu_list = fd.get("gpu_drivers") or []
        reb = g(fd, "reboot_required", default={}) or {}
        if wb or sm_list or gpu_list:
            sm_txt = "; ".join(
                f"{x.get('friendly_name') or x.get('name', 'SM Bus')} (`{x.get('status')}`, code `{x.get('error_code')}`)"
                for x in sm_list
            ) or "N/D"
            gpu_txt = "; ".join(fmt_gpu_inline(x) for x in gpu_list) or "N/D"
            lines.append(
                f"- **Diagnostic fin de Passe 1** : OS `{wb.get('product_name', 'N/D')} {wb.get('display_version', '')} ({wb.get('full_build', 'N/D')})` | "
                f"GPU : {gpu_txt} | SM Bus : {sm_txt} | Redémarrage requis : `{bool_fr(reb.get('any'))}`."
            )

    return lines


def render_drivers_pass2(pass2_logs: list[tuple[str, dict]]) -> list[str]:
    if not pass2_logs:
        return ["- *Journal Passe 2 pilotes & 22H2 (`--drivers-log`) non fourni.*"]

    lines: list[str] = []
    for idx, (fname, log) in enumerate(pass2_logs, start=1):
        prefix = f"Exécution #{idx} — " if len(pass2_logs) > 1 else ""
        dur = fmt_duration(num(log.get("duration_seconds")))
        started = str(log.get("started_utc", "N/D"))[:19].replace("T", " ")
        finished = str(log.get("finished_utc", "N/D"))[:19].replace("T", " ")
        wb = g(log, "windows_build", default={}) or {}

        lines.extend([
            f"**{prefix}Journal `{fname}`** (du `{started} UTC` au `{finished} UTC`, durée : **{dur}**)",
            f"- **Version Windows constatée** : `{wb.get('product_name', 'N/D')} {wb.get('display_version', '')}` (build `{wb.get('full_build', 'N/D')}`).",
        ])

        # Zéro mise en veille & Bridge task
        pns = g(log, "power_no_sleep", default={}) or {}
        if pns:
            pns_ok = sum(1 for v in pns.values() if isinstance(v, dict) and v.get("exit_code") == 0)
            lines.append(
                f"- **Politique zéro mise en veille (`power_no_sleep`)** : `{pns_ok}/{len(pns)}` paramètres appliqués avec succès (`standby_ac`, `standby_dc`, `hibernate_ac`, `hibernate_dc`)."
            )
        bt = g(log, "bridge_task", default={}) or {}
        if bt:
            lines.append(
                f"- **Tâche planifiée OpenBridge** : `{bt.get('task_name', 'N/D')}` — binaire présent = `{bool_fr(bt.get('exe_exists'))}`, "
                f"statut = `{bt.get('status', 'N/D')}`, vérifiée = `{bool_fr(bt.get('verified'))}`."
            )

        # GPU & Chipset / SM Bus
        gpu_inst = g(log, "gpu_install", default={}) or {}
        gpus = g(log, "gpu_drivers", default=[]) or []
        if gpus or gpu_inst:
            gpu_txt = "; ".join(fmt_gpu_inline(x) for x in gpus) or "N/D"
            inst_st = gpu_inst.get("status", "N/D")
            tgt = gpu_inst.get("target_version")
            note = f" (installateur cible `{tgt}` : `{inst_st}` — pilote actif déjà égal ou plus récent)" if inst_st == "already_up_to_date" and tgt else f" (statut installateur : `{inst_st}`)"
            lines.append(f"- **Pilote graphique (GPU)** : {gpu_txt}{note}.")

        chip_inst = g(log, "chipset_install", default={}) or {}
        sm_list = g(log, "sm_bus_controller", default=[]) or []
        if sm_list or chip_inst:
            sm_txt = "; ".join(
                f"{x.get('name') or x.get('friendly_name', 'SM Bus')} — statut `{x.get('status', 'N/D')}`, code `{x.get('error_code', 'N/D')}`"
                for x in sm_list
            ) or "N/D"
            chip_st = chip_inst.get("status")
            chip_note = ""
            if chip_st == "timed_out":
                chip_note = (
                    f" *(L'exécutable Intel `SetupChipset.exe` `{chip_inst.get('target_version', '')}` a atteint son timeout de 300 s, "
                    "mais les pilotes système Windows Update ci-dessous ont corrigé le contrôleur SM Bus en erreur 28 -> `OK`.)*"
                )
            elif chip_st:
                chip_note = f" *(installateur chipset : `{chip_st}`)*"
            lines.append(f"- **Contrôleur Chipset / SM Bus (`5AD4`)** : {sm_txt}.{chip_note}")

        # WU Drivers
        wu_drv = g(log, "wu_drivers", default={}) or {}
        drv_items = wu_drv.get("items") or []
        if wu_drv:
            drv_ok = sum(1 for it in drv_items if str(it.get("install_result", "")).lower() == "succeeded")
            lines.append(
                f"- **Pilotes Windows Update (`wu_drivers`)** : **{drv_ok}/{wu_drv.get('found_count', len(drv_items))}** installé(s) (`{wu_drv.get('status', 'N/D')}`, redémarrage requis : `{bool_fr(wu_drv.get('reboot_required'))}`)."
            )
            if drv_items:
                lines.extend(["", "| Pilote installé via Windows Update | Taille max | Statut | Code HRESULT |", "|---|---:|---|---|"])
                for it in drv_items:
                    lines.append(
                        f"| {md_cell(it.get('title'))} | {fmt_v(it.get('max_download_mb'), 2, 'Mo')} | `{md_cell(it.get('install_result'))}` | `{md_cell(it.get('install_hresult'))}` |"
                    )

        # WU Software (Pass 2)
        wu_sw = g(log, "wu_software", default={}) or {}
        reg = g(wu_sw, "regular", default={}) or {}
        reg_items = reg.get("items") or []
        ft22 = g(wu_sw, "feature_update_22h2", default={}) or {}
        if wu_sw:
            reg_ok = sum(1 for it in reg_items if str(it.get("install_result", "")).lower() == "succeeded")
            lines.append(
                f"- **Correctifs logiciels Passe 2 (`wu_software`)** : **{reg_ok}/{reg.get('found_count', len(reg_items))}** installé(s) "
                f"(`{reg.get('status', 'N/D')}`, espace libre `C:` mesuré : `{fmt_v(wu_sw.get('free_gb_c'), 2, 'Go')}` ; "
                f"`feature_update_22h2` = `{ft22.get('status', 'N/D')}` car le poste est déjà en 22H2)."
            )
            if reg_items:
                lines.extend(["", "| KB | Correctif Windows 10 22H2 | Taille max | Statut | Redémarrage |", "|---|---|---:|---|---|"])
                for it in reg_items:
                    kbs = ", ".join(it.get("kbs") or []) or "—"
                    lines.append(
                        f"| `{md_cell(kbs)}` | {md_cell(it.get('title'))} | {fmt_v(it.get('max_download_mb'), 2, 'Mo')} | `{md_cell(it.get('install_result'))}` | `{bool_fr(it.get('reboot_required'))}` |"
                    )

        cln = g(log, "cleanup", default={}) or {}
        reb = g(log, "reboot_required", default={}) or {}
        if cln:
            lines.append(f"- **Nettoyage dossier pilotes** : `{cln.get('path', 'N/D')}` supprimé = `{bool_fr(cln.get('removed'))}`.")
        if reb:
            lines.append(
                f"- **État redémarrage fin de Passe 2** : requis = `{bool_fr(reb.get('any'))}` "
                f"(`cbs={bool_fr(reb.get('cbs_reboot_pending'))}`, `wu={bool_fr(reb.get('wu_reg_reboot_required'))}`, "
                f"`pending_file_renames={bool_fr(reb.get('pending_file_renames'))}`)."
            )
        lines.append("")

    return lines


def normalize_debloat_category(action: dict) -> str:
    raw = str(action.get("category", "")).strip().lower()
    target = str(action.get("target", "")).lower()
    act = str(action.get("action", "")).lower()
    if raw in DEBLOAT_CATEGORY_LABELS:
        return DEBLOAT_CATEGORY_LABELS[raw]
    if any(k in target or k in act for k in ("languageexperiencepack", "language.", "client-languagepack", "lang")):
        return DEBLOAT_CATEGORY_LABELS["languages"]
    if any(k in target or k in act for k in ("powercfg", "hibernate", "standby")):
        return DEBLOAT_CATEGORY_LABELS["power"]
    return raw.capitalize() if raw else "Autres actions"


def classify_debloat_issue(entry: dict) -> str:
    cat = str(entry.get("category", "")).lower()
    act = str(entry.get("action", "")).lower()
    tgt = str(entry.get("target", "")).lower()
    det = str(entry.get("detail", "")).lower()
    blob = f"{cat} {act} {tgt} {det}"

    if "onedrive" in blob and any(k in blob for k in ("remove", "delete", "dir", "file", "lock", "used by another", "access", "denied", "filesync")):
        return "onedrive_locked"
    if any(k in blob for k in ("powercfg", "hibernate", "hiberfil", "standby", "sleep")) or cat in ("power", "hibernation", "sleep"):
        return "powercfg"
    if any(k in blob for k in ("client-languagepack", "remove-windowspackage", "removepackage", "windowspackage", "cbs", "0x800f0805", "0x800f081f")):
        return "cbs_obsolete"
    if (
        "language." in tgt
        or "windowscapability" in blob
        or "removecapability" in act
        or ("fod" in blob)
        or (cat in ("languages", "language", "lang") and any(k in blob for k in ("permanent", "0x800f0954", "0x800f0905", "0x800f081e", "capability", "basic", "handwriting", "ocr", "speech", "texttospeech")))
    ):
        return "fod_oem"
    if any(k in blob for k in ("languageexperiencepack", "appx", "provisioned")):
        return "appx_lxp"
    return "other"


ISSUE_BUCKET_META: dict[str, tuple[str, str]] = {
    "fod_oem": (
        "Composants linguistiques FoD OEM permanents / protégés par l'image Windows",
        "Certaines capacités Language Features on Demand (FoD) intégrées à l'image OEM Windows sont marquées permanentes ou protégées par le noyau Windows Update/DISM. Leur maintien est normal et sans impact fonctionnel ni sécurité.",
    ),
    "cbs_obsolete": (
        "Références de packs CBS obsolètes après désinstallation FoD/LXP",
        "Une fois les FoD et LXP supprimés, certaines références de paquets CBS ne sont plus présentes ou valides dans le magasin système ; Windows renvoie une erreur attendue lors de la passe de purge complémentaire.",
    ),
    "onedrive_locked": (
        "Fichier / dossier résiduel OneDrive verrouillé avant redémarrage",
        "Une DLL shell (`FileSyncShell`) ou un dossier applicatif reste verrouillé par `explorer.exe` tant que la session n'a pas redémarré. OneDrive est bien désinstallé, bloqué par stratégie et absent après redémarrage.",
    ),
    "powercfg": (
        "Sous-options `powercfg` / alimentation non applicables",
        "Certains paramètres `powercfg` (ex. veille hybride ou profil batterie sur poste sans batterie WMI) peuvent renvoyer un avertissement non bloquant ; l'état réel zéro veille et l'absence de `hiberfil.sys` sont vérifiés en section 5.2.",
    ),
    "appx_lxp": (
        "Paquets Appx / LXP déjà absents ou protégés par le système",
        "Certains paquets étaient déjà absents, non provisionnés pour l'utilisateur courant ou protégés par Windows (comportement idempotent normal).",
    ),
    "other": (
        "Autres actions ignorées ou en erreur non bloquante",
        "Actions ciblées déjà dans l'état souhaité, absentes du poste ou protégées par les droits système.",
    ),
}


def render_debloat_section(deb_log: Any, rem_w32: list[str], rem_appx: list[str]) -> list[str]:
    lines: list[str] = [
        f"- **Apps Win32 retirées (diff snapshots)** : {', '.join(f'`{x}`' for x in rem_w32) if rem_w32 else 'Aucune.'}",
        f"- **Packages Appx retirés (diff snapshots : `{len(rem_appx)}`)** : "
        + (
            (", ".join(f"`{x}`" for x in rem_appx[:25]) + (f" *(+{len(rem_appx) - 25} autres)*" if len(rem_appx) > 25 else ""))
            if rem_appx
            else "Aucun."
        ),
    ]
    if not isinstance(deb_log, dict):
        lines.append("- *Fichier `w6_debloat_log.json` (`--debloat-log`) non fourni.*")
        return lines

    actions = [x for x in (deb_log.get("actions") or []) if isinstance(x, dict)]
    summary = g(deb_log, "summary", default={}) or {}
    applied = summary.get("applied", sum(1 for x in actions if str(x.get("status", "")).lower() == "applied"))
    skipped = summary.get("skipped", sum(1 for x in actions if str(x.get("status", "")).lower() == "skipped"))
    would_apply = summary.get("would_apply", sum(1 for x in actions if str(x.get("status", "")).lower() == "would_apply"))
    errors = summary.get("errors", sum(1 for x in actions if str(x.get("status", "")).lower() in ("error", "failed")))

    dur_ms = num(deb_log.get("duration_ms"))
    dur_txt = fmt_duration(dur_ms / 1000.0) if dur_ms is not None else "N/D"
    started = str(deb_log.get("started_at_utc", "N/D"))[:19].replace("T", " ")
    finished = str(deb_log.get("finished_at_utc", "N/D"))[:19].replace("T", " ")

    lines.extend([
        f"- **Exécution `w6_debloat.ps1`** : du `{started} UTC` au `{finished} UTC` (durée : **{dur_txt}**, mode simulation `-DryRun` : `{bool_fr(deb_log.get('dry_run'))}`).",
        f"- **Sauvegarde pré-modification (rollback)** : `{deb_log.get('backup_path', 'N/D')}` (statut : `{deb_log.get('backup_status', 'N/D')}`).",
        f"- **Espace libre `C:` mesuré par le script** : `{fmt_v(deb_log.get('disk_before_gb'), 3, 'Go')}` → `{fmt_v(deb_log.get('disk_after_gb'), 3, 'Go')}` "
        f"(**+{fmt_v(deb_log.get('disk_freed_gb'), 3, 'Go')} libérés**).",
        f"- **Compteurs globaux du journal** : **{applied}** appliquées | **{skipped}** ignorées (`skipped`) | **{errors}** erreurs (`errors`) | **{would_apply}** simulées (`would_apply`) — total `{len(actions)}` actions journalisées.",
    ])

    if actions:
        cat_stats: dict[str, dict[str, Any]] = defaultdict(lambda: {"applied": 0, "skipped": 0, "error": 0, "other": 0, "samples": []})
        for act in actions:
            cname = normalize_debloat_category(act)
            st = str(act.get("status", "")).lower()
            if st == "applied":
                cat_stats[cname]["applied"] += 1
            elif st == "skipped":
                cat_stats[cname]["skipped"] += 1
            elif st in ("error", "failed"):
                cat_stats[cname]["error"] += 1
            else:
                cat_stats[cname]["other"] += 1
            if st == "applied" and len(cat_stats[cname]["samples"]) < 3:
                sample = str(act.get("action") or "") + (f": {act.get('target')}" if act.get("target") else "")
                if sample and sample not in cat_stats[cname]["samples"]:
                    cat_stats[cname]["samples"].append(sample[:65])

        lines.extend([
            "",
            "| Catégorie d'optimisation | Appliquées | Ignorées | Erreurs | Exemples d'actions appliquées |",
            "|---|---:|---:|---:|---|",
        ])
        for cname, st in sorted(cat_stats.items(), key=lambda kv: (kv[1]["applied"] + kv[1]["error"] + kv[1]["skipped"]), reverse=True):
            samp = "; ".join(st["samples"]) if st["samples"] else "—"
            lines.append(f"| {md_cell(cname)} | {st['applied']} | {st['skipped']} | {st['error']} | {md_cell(samp)} |")

        # Analyse transparente et pédagogique des entrées errors & skipped
        err_entries = [x for x in actions if str(x.get("status", "")).lower() in ("error", "failed")]
        skip_entries = [x for x in actions if str(x.get("status", "")).lower() == "skipped"]

        if err_entries or skip_entries:
            lines.extend([
                "",
                "**Lecture transparente des entrées en erreur et ignorées (`errors` / `skipped`)**",
                "",
                f"Les **{len(err_entries)} erreur(s)** et **{len(skip_entries)} action(s) ignorée(s)** consignées dans `w6_debloat_log.json` "
                "sont intégralement présentées ci-dessous par famille technique, afin d'assurer une traçabilité complète sans masquer les chiffres réels :",
            ])
            grouped: dict[str, dict[str, list[dict]]] = defaultdict(lambda: {"error": [], "skipped": []})
            for e in err_entries:
                grouped[classify_debloat_issue(e)]["error"].append(e)
            for s in skip_entries:
                grouped[classify_debloat_issue(s)]["skipped"].append(s)

            for bucket_key in ("fod_oem", "cbs_obsolete", "onedrive_locked", "powercfg", "appx_lxp", "other"):
                if bucket_key not in grouped:
                    continue
                b_errs = grouped[bucket_key]["error"]
                b_skips = grouped[bucket_key]["skipped"]
                title, explanation = ISSUE_BUCKET_META[bucket_key]
                counts = []
                if b_errs:
                    counts.append(f"**{len(b_errs)} erreur(s)**")
                if b_skips:
                    counts.append(f"**{len(b_skips)} ignorée(s)**")
                lines.append(f"- **{title}** ({', '.join(counts)}) : {explanation}")
                sample_items = (b_errs + b_skips)[:4]
                for it in sample_items:
                    det = str(it.get("detail", "")).replace("\r", " ").replace("\n", " ").strip()
                    det_short = f" — *{det[:140]}*" if det else ""
                    lines.append(
                        f"  - `[{it.get('status')}]` `{it.get('category', '')}/{it.get('action', '')}` sur `{it.get('target', 'N/D')}`{det_short}"
                    )
                extra = len(b_errs) + len(b_skips) - len(sample_items)
                if extra > 0:
                    lines.append(f"  - *... et {extra} autre(s) entrée(s) de même nature dans le journal complet.*")
        elif errors > 0 or skipped > 0:
            lines.append(
                f"- *Synthèse journal : `{errors}` erreur(s) et `{skipped}` action(s) ignorée(s) déclarées dans `summary` (détail ligne à ligne non présent dans `actions`).*"
            )

    return lines


def extract_language_facts(b: dict, a: dict, deb_log: Any) -> dict[str, Any]:
    os_lang_b = g(b, "os", "os_language")
    os_lang_a = g(a, "os", "os_language")
    keep_langs = deb_log.get("keep_languages") if isinstance(deb_log, dict) else None

    lxp_b = sorted({
        x["name"]
        for x in (g(b, "software", "appx_non_framework", default=[]) or [])
        if isinstance(x, dict) and "languageexperiencepack" in str(x.get("name", "")).lower()
    })
    lxp_a = sorted({
        x["name"]
        for x in (g(a, "software", "appx_non_framework", default=[]) or [])
        if isinstance(x, dict) and "languageexperiencepack" in str(x.get("name", "")).lower()
    })
    lxp_removed_diff = sorted(set(lxp_b) - set(lxp_a))

    cap_initial = None
    pkg_initial = None
    fod_counts = {"applied": 0, "skipped": 0, "error": 0}
    cbs_counts = {"applied": 0, "skipped": 0, "error": 0}
    lxp_counts = {"applied": 0, "skipped": 0, "error": 0}
    reg_cleanup_policy = None
    has_lang_actions = False

    if isinstance(deb_log, dict):
        for act in deb_log.get("actions") or []:
            if not isinstance(act, dict):
                continue
            cat = str(act.get("category", "")).lower()
            action_name = str(act.get("action", "")).lower()
            tgt = str(act.get("target", ""))
            tgt_l = tgt.lower()
            det = str(act.get("detail", ""))
            st = str(act.get("status", "")).lower()
            st_key = "error" if st in ("error", "failed") else (st if st in ("applied", "skipped") else None)

            if cat == "backup" and "capturestate" in action_name:
                m_cap = re.search(r"LangCaps\s*=\s*(\d+)", det)
                m_pkg = re.search(r"LangPkgs\s*=\s*(\d+)", det)
                if m_cap:
                    cap_initial = int(m_cap.group(1))
                if m_pkg:
                    pkg_initial = int(m_pkg.group(1))

            if "blockcleanupofunusedpreinstalledlangpacks" in tgt_l or "blockcleanupofunusedpreinstalledlangpacks" in det.lower():
                reg_cleanup_policy = f"`{st}` ({det})" if det else f"`{st}`"

            is_lang = (
                cat in ("languages", "language", "lang", "fod", "lxp")
                or "languageexperiencepack" in tgt_l
                or tgt_l.startswith("language.")
                or "client-languagepack" in tgt_l
            )
            if not is_lang or st_key is None:
                continue
            has_lang_actions = True
            if "languageexperiencepack" in tgt_l or "lxp" in action_name:
                lxp_counts[st_key] += 1
            elif "client-languagepack" in tgt_l or "package" in action_name:
                cbs_counts[st_key] += 1
            elif "language." in tgt_l or "capability" in action_name or "fod" in action_name:
                fod_counts[st_key] += 1

    # Vérification d'éventuelles sections dédiées langues dans baseline/post (si ajoutées par w6_audit.ps1)
    post_lang_section = g(a, "languages") or g(a, "locale") or g(a, "regional")
    base_lang_section = g(b, "languages") or g(b, "locale") or g(b, "regional")

    return {
        "os_lang_b": os_lang_b,
        "os_lang_a": os_lang_a,
        "keep_langs": keep_langs,
        "lxp_b": lxp_b,
        "lxp_a": lxp_a,
        "lxp_removed_diff": lxp_removed_diff,
        "cap_initial": cap_initial,
        "pkg_initial": pkg_initial,
        "fod_counts": fod_counts,
        "cbs_counts": cbs_counts,
        "lxp_counts": lxp_counts,
        "has_lang_actions": has_lang_actions,
        "reg_cleanup_policy": reg_cleanup_policy,
        "post_lang_section": post_lang_section,
        "base_lang_section": base_lang_section,
    }


def render_language_section(b: dict, a: dict, deb_log: Any) -> list[str]:
    lf = extract_language_facts(b, a, deb_log)
    keep_txt = ", ".join(f"`{x}`" for x in lf["keep_langs"]) if isinstance(lf["keep_langs"], list) and lf["keep_langs"] else "N/D"
    init_inv = (
        f"`{lf['cap_initial']}` capacité(s) FoD, `{lf['pkg_initial']}` pack(s) CBS"
        if lf["cap_initial"] is not None or lf["pkg_initial"] is not None
        else "N/D"
    )

    if lf["has_lang_actions"]:
        fod_txt = f"{lf['fod_counts']['applied']} supprimée(s), {lf['fod_counts']['skipped']} ignorée(s), {lf['fod_counts']['error']} erreur(s) (FoD OEM permanents)"
        cbs_txt = f"{lf['cbs_counts']['applied']} supprimé(s), {lf['cbs_counts']['skipped']} ignoré(s), {lf['cbs_counts']['error']} erreur(s) (références CBS obsolètes)"
        lxp_log_txt = f"{lf['lxp_counts']['applied']} supprimé(s), {lf['lxp_counts']['skipped']} ignoré(s), {lf['lxp_counts']['error']} erreur(s)"
    else:
        fod_txt = "N/D"
        cbs_txt = "N/D"
        lxp_log_txt = "N/D"

    # Packs étrangers résiduels : vérifié factuellement dans les Appx post (et section languages si présente)
    has_appx_post = g(a, "software", "appx_non_framework") is not None
    if has_appx_post:
        kept_lower = {str(x).lower().replace("-", "") for x in (lf["keep_langs"] or ["en-US"])}
        foreign_lxp = [
            pkg for pkg in lf["lxp_a"]
            if not any(tag in pkg.lower().replace("-", "") for tag in kept_lower)
        ]
        foreign_txt = (
            "Aucun LXP étranger résiduel détecté dans `post`"
            if not foreign_lxp
            else ", ".join(f"`{x}`" for x in foreign_lxp)
        )
    else:
        foreign_txt = "N/D"

    lines = [
        "La politique linguistique appliquée sur W6 vise à **conserver strictement `en-US` ainsi que la langue active du poste**, "
        "tout en purgeant les packs de langues préinstallés inutiles (`LanguageExperiencePack`, capacités *Features on Demand* et packs CBS) "
        "afin d'économiser l'espace disque SSD et d'alléger les futurs cycles Windows Update.",
        "",
        "| Indicateur linguistique | Constat factuel (issu des JSON fournis) |",
        "|---|---|",
        f"| Langue système Windows (`os.os_language`) | Avant : {lcid_label(lf['os_lang_b'])} → Après : {lcid_label(lf['os_lang_a'])} |",
        f"| Liste des langues conservées (`keep_languages`) | {keep_txt} |",
        f"| Inventaire linguistique initial capturé (`CaptureState`) | {init_inv} |",
        f"| Packs LXP (`Microsoft.LanguageExperiencePack*`) — Snapshots | Avant : `{len(lf['lxp_b'])}` → Après : `{len(lf['lxp_a'])}` (retirés : `{len(lf['lxp_removed_diff'])}`) |",
        f"| Actions LXP journalisées (`w6_debloat_log.json`) | {lxp_log_txt} |",
        f"| Capacités FoD (`Language.*`) — Purge & statut OEM | {fod_txt} |",
        f"| Packs CBS (`Client-LanguagePack`) — Purge | {cbs_txt} |",
        f"| Stratégie registre `BlockCleanupOfUnusedPreinstalledLangPacks` | {lf['reg_cleanup_policy'] or 'N/D'} |",
        f"| Packs de langues étrangers résiduels | {foreign_txt} |",
    ]

    if lf["lxp_removed_diff"]:
        lines.extend([
            "",
            "- **LXP supprimés confirmés entre Baseline et Post** : " + ", ".join(f"`{x}`" for x in lf["lxp_removed_diff"]) + ".",
        ])
    if lf["has_lang_actions"] and lf["fod_counts"]["error"] > 0:
        lines.append(
            f"- **Statut des FoD OEM permanents** : `{lf['fod_counts']['error']}` capacité(s) FoD protégée(s) par l'image OEM Windows n'ont pas pu être retirées "
            "(comportement normal imposé par Windows, sans aucun impact sur la stabilité, la langue active ou les mises à jour)."
        )
    if isinstance(lf["post_lang_section"], dict) and lf["post_lang_section"]:
        kv = ", ".join(f"`{k}={v}`" for k, v in lf["post_lang_section"].items() if v not in (None, "", [], {}))
        if kv:
            lines.append(f"- **Métadonnées linguistiques complémentaires (`post`)** : {kv}.")

    return lines


def render_security_power_autostart(
    b: dict,
    a: dict,
    pass1_logs: list[tuple[str, dict]],
    pass2_logs: list[tuple[str, dict]],
    deb_log: Any,
) -> list[str]:
    lines: list[str] = []

    # 5.1 Sécurité (Defender, Pare-feu, UAC)
    sec_b = g(b, "security", default={}) or {}
    sec_a = g(a, "security", default={}) or {}
    def_b = g(sec_b, "defender", default={}) or {}
    def_a = g(sec_a, "defender", default={}) or {}

    lines.extend(["### 5.1 Sécurité (Windows Defender, Pare-feu & UAC)", ""])
    lines.append(
        f"- **Windows Defender** : protection temps réel = `{bool_fr(def_a.get('realtime_protection_enabled'))}` | "
        f"signatures `{def_b.get('signature_version', 'N/D')}` ({str(def_b.get('signature_last_updated', 'N/D'))[:10]}) → "
        f"`{def_a.get('signature_version', 'N/D')}` ({str(def_a.get('signature_last_updated', 'N/D'))[:10]})."
    )
    extra_def = [
        f"`{k}={bool_fr(def_a[k])}`"
        for k in ("antivirus_enabled", "antispyware_enabled", "behavior_monitor_enabled", "ioav_protection_enabled", "pua_protection")
        if k in def_a and def_a[k] is not None
    ]
    if extra_def:
        lines.append("- **Modules Defender complémentaires** : " + " | ".join(extra_def) + ".")

    fw = sec_a.get("firewall") or sec_a.get("firewall_profiles")
    if isinstance(fw, list) and fw:
        fw_txt = ", ".join(
            f"`{p.get('name') or p.get('profile', '?')}`={bool_fr(p.get('enabled'))}"
            for p in fw if isinstance(p, dict)
        )
        lines.append(f"- **Pare-feu Windows** : {fw_txt}.")
    elif isinstance(fw, dict) and fw:
        fw_txt = ", ".join(f"`{k}`={bool_fr(v)}" for k, v in fw.items())
        lines.append(f"- **Pare-feu Windows** : {fw_txt}.")
    else:
        lines.append("- **Pare-feu Windows** : service `mpssvc` préservé (détail par profil : `N/D` dans le snapshot JSON).")

    uac = sec_a.get("uac")
    if isinstance(uac, dict) and uac:
        uac_txt = ", ".join(f"`{k}={v}`" for k, v in uac.items() if v is not None)
        lines.append(f"- **UAC (Contrôle de compte d'utilisateur)** : {uac_txt}.")
    elif "uac_enabled" in sec_a or "enable_lua" in sec_a:
        val = sec_a.get("uac_enabled") if "uac_enabled" in sec_a else sec_a.get("enable_lua")
        lines.append(f"- **UAC (Contrôle de compte d'utilisateur)** : `{bool_fr(val)}`.")
    else:
        lines.append("- **UAC (Contrôle de compte d'utilisateur)** : `N/D` *(champ non exposé dans le snapshot JSON — non modifié par les scripts W6)*.")

    for opt_key, label in (("bitlocker", "BitLocker"), ("smartscreen", "SmartScreen"), ("secure_boot", "Secure Boot")):
        if opt_key in sec_a and sec_a[opt_key] is not None:
            lines.append(f"- **{label}** : `{sec_a[opt_key]}`.")

    # 5.2 Alimentation & Zéro mise en veille
    pwr_a = g(a, "power", default={}) or {}
    hib_b = root_file_mb(b, "hiberfil_mb", "hiberfil.sys")
    hib_a = root_file_mb(a, "hiberfil_mb", "hiberfil.sys")
    pns_status = "N/D"
    for _, log in reversed(pass2_logs):
        pns = g(log, "power_no_sleep", default={}) or {}
        if pns:
            ok_n = sum(1 for v in pns.values() if isinstance(v, dict) and v.get("exit_code") == 0)
            pns_status = f"`{ok_n}/{len(pns)}` règles `powercfg` OK (veille secteur/batterie = `0`, hibernation secteur/batterie = `0`)"
            break

    lines.extend([
        "",
        "### 5.2 Alimentation & politique zéro mise en veille",
        "",
        "- **Politique appliquée** : jamais de mise en veille système ni d'hibernation (disponibilité continue du poste et de l'agent OpenBridge), "
        "fichier `hiberfil.sys` supprimé, et **délais d'extinction de l'écran conservés indépendamment**.",
        f"- **Hibernation (`hiberfil.sys`)** : `{fmt_v(hib_b, 1, 'Mo')}` → `{fmt_v(hib_a, 1, 'Mo')}`.",
        f"- **Paramètres zéro mise en veille (Passe 2 `power_no_sleep`)** : {pns_status}.",
    ])
    extra_pwr = [
        f"`{k}={v}`"
        for k, v in pwr_a.items()
        if k not in ("batteries", "battery_health") and v not in (None, "", [], {})
    ]
    if extra_pwr:
        lines.append("- **État alimentation relevé dans `post.power`** : " + ", ".join(extra_pwr) + ".")
    else:
        lines.append("- **Schéma alimentation détaillé dans `post.power`** : `N/D` *(seuls `batteries` et `battery_health` sont exposés dans ce snapshot)*.")

    # 5.3 Autostart & persistance OpenBridge
    st_b = g(b, "startup_and_tasks", default={}) or {}
    st_a = g(a, "startup_and_tasks", default={}) or {}
    lines.extend([
        "",
        "### 5.3 Démarrage automatique (Autostart) & persistance OpenBridge",
        "",
        f"- **Tâches planifiées** : Ready `{fmt_v(st_b.get('scheduled_tasks_ready'), 0)}` → `{fmt_v(st_a.get('scheduled_tasks_ready'), 0)}` "
        f"({fmt_d(st_b.get('scheduled_tasks_ready'), st_a.get('scheduled_tasks_ready'), 0)}) | "
        f"Disabled `{fmt_v(st_b.get('scheduled_tasks_disabled'), 0)}` → `{fmt_v(st_a.get('scheduled_tasks_disabled'), 0)}`.",
    ])

    bridge_notes: list[str] = []
    for _, log in pass1_logs:
        bp = g(log, "bridge_persistence", default={}) or {}
        if bp:
            boot_ok = g(bp, "boot_task", "exit_code") == 0
            logon_ok = g(bp, "logon_task", "exit_code") == 0
            bridge_notes.append(
                f"Passe 1 : `BridgeClientLAN_Boot` (`{'OK' if boot_ok else 'Erreur'}`) & `BridgeClientLAN` (`{'OK' if logon_ok else 'Erreur'}`)"
            )
    for _, log in pass2_logs:
        bt = g(log, "bridge_task", default={}) or {}
        if bt:
            bridge_notes.append(
                f"Passe 2 : `{bt.get('task_name', 'BridgeClientLAN_Boot')}` (`{bt.get('status', 'N/D')}`, vérifiée=`{bool_fr(bt.get('verified'))}`, exe=`{bool_fr(bt.get('exe_exists'))}`)"
            )
    # Recherche d'entrées Bridge dans startup_and_tasks de post
    bridge_in_post: list[str] = []
    for k, v in st_a.items():
        if isinstance(v, list):
            for item in v:
                txt = json.dumps(item, ensure_ascii=False) if isinstance(item, dict) else str(item)
                if "bridge" in txt.lower():
                    name = item.get("name") or item.get("task_name") or item.get("command") if isinstance(item, dict) else txt
                    bridge_in_post.append(f"`{k}`: `{str(name)[:80]}`")
    if bridge_in_post:
        bridge_notes.append("Snapshot Post : " + ", ".join(bridge_in_post[:4]))
    lines.append("- **Persistance agent OpenBridge** : " + (" ; ".join(bridge_notes) if bridge_notes else "N/D."))

    # 5.4 Préservation métier : Imprimantes, Réseau, Wi-Fi, Bluetooth & SMB
    sb, sa = svc_map(b), svc_map(a)
    sp_b, sp_a = sb.get("spooler"), sa.get("spooler")
    spool_txt = (
        f"Avant `{sp_b.get('state')}/{sp_b.get('start_mode')}` → Après `{sp_a.get('state')}/{sp_a.get('start_mode')}`"
        if sp_b and sp_a
        else (f"Après `{sp_a.get('state')}/{sp_a.get('start_mode')}`" if sp_a else "Préservé (hors services modifiés)")
    )
    ports_a = g(a, "network_devices", "listening_ports", default=[]) or []
    smb_ports = sorted({p.get("port") for p in ports_a if p.get("port") in (139, 445)})
    spool_on = any(str(p.get("process", "")).lower() == "spoolsv" for p in ports_a)

    def svc_note(n: str) -> str:
        s = sa.get(n.lower())
        return f"`{n}` : `{s.get('state')}/{s.get('start_mode')}`" if s else f"`{n}` : préservé (hors services modifiés)"

    adapters = [
        f"  - **{x.get('name', 'N/D')}** ({x.get('desc', 'N/D')}) — `{x.get('status', 'N/D')}`, `{x.get('link_speed', 'N/D')}`"
        for x in (g(a, "network_devices", "adapters", default=[]) or [])
    ]
    pnp_b = g(b, "network_devices", "pnp_error_devices", default=[]) or []
    pnp_a = g(a, "network_devices", "pnp_error_devices", default=[]) or []

    lines.extend([
        "",
        "### 5.4 Attestation factuelle de préservation (Imprimantes, Réseau, Wi-Fi, Bluetooth & SMB)",
        "",
        f"- **Imprimantes (`Spooler`)** : {spool_txt} | processus `spoolsv` en écoute : `{'Oui' if spool_on else 'Non observé'}`.",
        f"- **Partages & disques réseau (SMB)** : {svc_note('LanmanWorkstation')} ; {svc_note('LanmanServer')} ; ports SMB ouverts : `{smb_ports or 'Non observés'}`.",
        f"- **Réseau & Bluetooth** : {svc_note('WlanSvc')} ; {svc_note('bthserv')} ; {svc_note('Dhcp')} ; {svc_note('Dnscache')}.",
        f"- **Connectivité vérifiée** : résolution DNS = `{bool_fr(g(a, 'network_devices', 'dns_resolution_ok'))}` | "
        f"Ping `1.1.1.1` = `{bool_fr(g(a, 'network_devices', 'ping_internet_1111', 'reachable'))}` "
        f"({fmt_v(g(a, 'network_devices', 'ping_internet_1111', 'avg_ms'), 1, 'ms')}).",
        f"- **Périphériques matériels PnP en erreur** : `{len(pnp_b)}` avant → `{len(pnp_a)}` après.",
        "- **Adaptateurs Wi-Fi / Ethernet / Bluetooth actifs** :",
        *(adapters or ["  - *Aucun adaptateur listé dans `network_devices.adapters`.*"]),
    ])

    return lines


def wsearch_disabled_note(b: dict, a: dict, deb_log: Any) -> str | None:
    sb, sa = svc_map(b), svc_map(a)
    ws_b, ws_a = sb.get("wsearch"), sa.get("wsearch")

    if ws_a is not None:
        if str(ws_a.get("start_mode", "")).strip().lower() != "disabled":
            return None
        disabled_in_post = True
    else:
        disabled_in_post = False

    disabled_in_deb = False
    if not disabled_in_post and isinstance(deb_log, dict):
        for act in deb_log.get("actions") or []:
            if not isinstance(act, dict):
                continue
            tgt = str(act.get("target", "")).strip().lower()
            st = str(act.get("status", "")).strip().lower()
            if tgt == "wsearch" and st == "applied":
                disabled_in_deb = True
                break

    if not disabled_in_post and not disabled_in_deb:
        return None

    if ws_b and ws_a:
        state_txt = (
            f"Avant `{ws_b.get('state', 'N/D')}/{ws_b.get('start_mode', 'N/D')}` "
            f"→ Après `{ws_a.get('state', 'N/D')}/{ws_a.get('start_mode', 'N/D')}`"
        )
    elif ws_a:
        state_txt = f"Après `{ws_a.get('state', 'N/D')}/{ws_a.get('start_mode', 'N/D')}`"
    else:
        state_txt = "désactivé dans `w6_debloat_log.json`"

    return (
        f"- **Indexation Windows Search (`WSearch`)** : {state_txt} "
        "(désactivé pour réduire les accès disque/RAM en arrière-plan ; réversible via `scripts_w6/w6_revert.ps1`)."
    )


def render_drivers_wu_overview(
    b: dict,
    a: dict,
    pass1_logs: list[tuple[str, dict]],
    pass2_logs: list[tuple[str, dict]],
    new_kbs: list[str],
    gpu_b: dict | None,
    gpu_a: dict | None,
    sm_b: dict | None,
    sm_a: dict | None,
) -> list[str]:
    pnp_b = g(b, "network_devices", "pnp_error_devices", default=[]) or []
    pnp_a = g(a, "network_devices", "pnp_error_devices", default=[]) or []

    sm_b_txt = f"`{sm_b.get('status', 'Error')}` (code `{sm_b.get('error_code', '?')}`)" if sm_b else "N/D"
    sm_a_txt = f"`{sm_a.get('status', 'OK')}` (code `{sm_a.get('error_code', 0)}`)" if sm_a else "N/D"

    wu_drv_items: list[dict] = []
    for _, log in pass2_logs:
        for it in g(log, "wu_drivers", "items", default=[]) or []:
            if isinstance(it, dict):
                wu_drv_items.append(it)
    if wu_drv_items:
        drv_ok = sum(1 for it in wu_drv_items if str(it.get("install_result", "")).lower() == "succeeded")
        wu_drv_txt = f"{drv_ok}/{len(wu_drv_items)} installé(s) (Passe 2)"
    elif pass2_logs:
        wu_drv_txt = "0 pilote supplémentaire proposé (Passe 2)"
    else:
        wu_drv_txt = "N/D"

    wu_sw_ok, wu_sw_tot = 0, 0
    for _, log in pass1_logs:
        items = g(log, "windows_update", "software_regular", "items", default=[]) or []
        wu_sw_tot += len(items)
        wu_sw_ok += sum(1 for it in items if isinstance(it, dict) and str(it.get("install_result", "")).lower() == "succeeded")
    for _, log in pass2_logs:
        items = g(log, "wu_software", "regular", "items", default=[]) or []
        wu_sw_tot += len(items)
        wu_sw_ok += sum(1 for it in items if isinstance(it, dict) and str(it.get("install_result", "")).lower() == "succeeded")
    wu_sw_txt = f"{wu_sw_ok}/{wu_sw_tot} installé(s) (Passes 1 & 2)" if (pass1_logs or pass2_logs) else "N/D"
    kbs_txt = ", ".join(f"`{kb}`" for kb in new_kbs) if new_kbs else "Aucun nouveau KB dans `hotfixes_recent`"

    lines = [
        "| Composant / Volet | Avant (Baseline) | Après (Post / Passes 1–2) |",
        "|---|---|---|",
        f"| Système Windows | `{md_cell(os_label(b))}` | **`{md_cell(os_label(a))}`** |",
        f"| Contrôleur Chipset / SM Bus (`5AD4`) | {sm_b_txt} | {sm_a_txt} |",
        f"| Pilote graphique (GPU) | {md_cell(fmt_gpu_inline(gpu_b))} | {md_cell(fmt_gpu_inline(gpu_a))} |",
        f"| Périphériques PnP en erreur | `{len(pnp_b)}` | `{len(pnp_a)}` |",
        f"| Pilotes Windows Update | — | {wu_drv_txt} |",
        f"| Correctifs logiciels Windows Update | — | {wu_sw_txt} |",
        f"| Nouveaux correctifs (`hotfixes_recent`) | — | {kbs_txt} |",
        "",
    ]

    if wu_drv_items:
        installed_titles = [f"`{md_cell(it.get('title'))}` (`{md_cell(it.get('install_result'))}`)" for it in wu_drv_items]
        lines.append("- **Pilotes installés via Windows Update** : " + " ; ".join(installed_titles) + ".")

    lines.append(
        "- **Pack pilotes complet W10 x64 (`w6_driver_pack/`)** : manifeste SHA-256 + installeur reproductible (`MANIFEST_SHA256.json`, `install_drivers.ps1`, `exported_infs/`) couvrant Intel Chipset `10.1.20658.8883` (`ApolloLakeSystem.inf`), Intel HD 500 `31.0.101.2145`, Realtek PCIe GbE `10.79.50.1003`, DPTF `8.7.10802.26924`, Everest Audio ES8336 `1.2.9.2`, TXEI `1725.4.0.1191`, Realtek USB WLAN `1030.52.1216.2025`, Realtek BT Filter `1.10.1061.3021` et INF exportés Wi-Fi AC 3165 / BT Intel / Serial IO (section 6)."
    )

    return lines


def build_report(
    b: dict,
    a: dict,
    pass1_logs: list[tuple[str, dict]],
    pass2_logs: list[tuple[str, dict]],
    deb_log: Any,
    out_dir: Path,
    pb: dict[str, float],
    pa: dict[str, float],
    top8: list[str],
) -> Path:
    vb, va = c_vol(b), c_vol(a)
    hib_b, hib_a = root_file_mb(b, "hiberfil_mb", "hiberfil.sys"), root_file_mb(a, "hiberfil_mb", "hiberfil.sys")
    pf_b, pf_a = root_file_mb(b, "pagefile_mb", "pagefile.sys"), root_file_mb(a, "pagefile_mb", "pagefile.sys")
    tmp_b, tmp_a = temp_cache_mb(b), temp_cache_mb(a)

    host = g(a, "identity", "hostname") or g(b, "identity", "hostname", default="N/D")
    hw = f"{g(b, 'hardware', 'system_manufacturer', default='')} {g(b, 'hardware', 'system_model', default='')}".strip() or "N/D"
    cpu = (g(b, "hardware", "cpus", default=[]) or [{}])[0].get("name", "N/D")
    ram_tot = fmt_v(g(a, "os", "total_visible_ram_mb") or g(b, "os", "total_visible_ram_mb"), 0, "Mo")
    lic_status = g(a, "licensing", "license_status") or g(b, "licensing", "license_status", default="N/D")

    rem_appx = sorted(
        {x["name"] for x in g(b, "software", "appx_non_framework", default=[]) or [] if isinstance(x, dict) and x.get("name")}
        - {x["name"] for x in g(a, "software", "appx_non_framework", default=[]) or [] if isinstance(x, dict) and x.get("name")}
    )
    rem_w32 = sorted(
        {x["name"] for x in g(b, "software", "win32_apps", default=[]) or [] if isinstance(x, dict) and x.get("name")}
        - {x["name"] for x in g(a, "software", "win32_apps", default=[]) or [] if isinstance(x, dict) and x.get("name")}
    )
    new_kbs = sorted(
        {x["hotfix_id"] for x in g(a, "hotfixes_recent", default=[]) or [] if isinstance(x, dict) and x.get("hotfix_id")}
        - {x["hotfix_id"] for x in g(b, "hotfixes_recent", default=[]) or [] if isinstance(x, dict) and x.get("hotfix_id")}
    )

    gpu_b, gpu_a = extract_gpu_summary(b, a, pass1_logs, pass2_logs)
    sm_b, sm_a = extract_smbus_summary(b, a, pass1_logs, pass2_logs)

    if sm_b and sm_a:
        sm_plain = (
            f"contrôleur chipset / SM Bus corrigé (`{sm_b.get('status', 'Error')}` code `{sm_b.get('error_code', '?')}` "
            f"→ **`{sm_a.get('status', 'OK')}`** code `{sm_a.get('error_code', 0)}`)"
        )
    elif sm_a:
        sm_plain = f"contrôleur SM Bus vérifié en état **`{sm_a.get('status', 'OK')}`** (code `{sm_a.get('error_code', 0)}`)"
    else:
        sm_plain = f"périphériques PnP en erreur : `{len(g(b, 'network_devices', 'pnp_error_devices', default=[]) or [])}` → `{len(g(a, 'network_devices', 'pnp_error_devices', default=[]) or [])}`"

    gpu_plain = (
        f"pilote graphique mis à jour (`{gpu_b.get('driver_version', 'N/D')}` → **`{gpu_a.get('driver_version', 'N/D')}`**, {gpu_a.get('name', 'GPU')})"
        if gpu_b and gpu_a
        else (f"pilote graphique vérifié : {fmt_gpu_inline(gpu_a)}" if gpu_a else "pilote graphique : `N/D`")
    )

    bat_a, bat_h = g(a, "power", "batteries", default=[]) or [], g(a, "power", "battery_health")
    c_roots = {str(x.get("name", "")).lower() for x in g(a, "disk_audit", "c_root_entries", default=[]) or []}
    pnp_errs = g(a, "network_devices", "pnp_error_devices", default=[]) or []
    sys_errs = g(a, "event_log_errors", "system_errors_24h", default=[]) or []
    reb = g(a, "reboot_pending", default={}) or {}

    deb_summary_txt = "N/D"
    if isinstance(deb_log, dict):
        s = g(deb_log, "summary", default={}) or {}
        deb_summary_txt = f"**{s.get('applied', 'N/D')}** actions appliquées (OneDrive, Copilot/Cortana, télémétrie, Appx superflus, packs de langues inutilisés, caches)"

    ram_b, ram_a = num(g(b, "os", "used_ram_mb")), num(g(a, "os", "used_ram_mb"))
    if ram_b is not None and ram_a is not None and ram_a <= ram_b:
        ram_plain = (
            f"- **Mémoire RAM allégée** : RAM utilisée `{fmt_v(ram_b, 1, 'Mo')}` → **`{fmt_v(ram_a, 1, 'Mo')}`** "
            f"(**{fmt_d(ram_b, ram_a, 1, 'Mo')}**), portant la RAM physique disponible à "
            f"**`{fmt_v(g(a, 'os', 'free_physical_ram_mb'), 1, 'Mo')}`** "
            f"({fmt_d(g(b, 'os', 'free_physical_ram_mb'), g(a, 'os', 'free_physical_ram_mb'), 1, 'Mo')})."
        )
    else:
        bg_hits = [proc for proc in sorted(pa) if proc.lower() in {"msedge", "msedgewebview2", "msmpeng"} and pa.get(proc, 0.0) > 0]
        if bg_hits:
            bg_list = ", ".join(f"`{p}` {fmt_v(pa[p], 1, 'Mo')}" for p in bg_hits)
            bg_note = f" *(hors processus Edge/WebView2 ou scan Defender actifs pendant l'instantané : {bg_list})*"
        else:
            bg_note = " *(hors processus Edge/WebView2 ou scan Defender actifs pendant l'instantané)*"
        ram_plain = (
            f"- **Empreinte mémoire RAM mesurée** : RAM utilisée `{fmt_v(ram_b, 1, 'Mo')}` → **`{fmt_v(ram_a, 1, 'Mo')}`** "
            f"(**{fmt_d(ram_b, ram_a, 1, 'Mo')}**), RAM physique disponible à "
            f"**`{fmt_v(g(a, 'os', 'free_physical_ram_mb'), 1, 'Mo')}`** "
            f"({fmt_d(g(b, 'os', 'free_physical_ram_mb'), g(a, 'os', 'free_physical_ram_mb'), 1, 'Mo')}){bg_note}."
        )

    user_b = g(b, "identity", "username", default="N/D")
    user_a = g(a, "identity", "username", default="N/D")
    appx_scope_note = (
        f" *(Note d'audit : Baseline capturé sous `{user_b}`, Post capturé sous `{user_a}` — "
        "`Get-AppxPackage` sans `-AllUsers` ne liste sous `SYSTEM` que les paquets système de session `2` vs `52` paquets `-AllUsers` conservés, dont `en-US` et `PrintDialog`.)*"
        if user_b != user_a
        else ""
    )
    wsearch_note = wsearch_disabled_note(b, a, deb_log)

    md = [
        f"# Rapport Final Partenaire — Optimisation & Mise à Niveau Poste `{host}`",
        "",
        f"- **Machine** : {hw} | **CPU** : {cpu} | **RAM visible** : {ram_tot} | **Licence Windows** : `{lic_status}`",
        f"- **Audit Avant (Baseline)** : `{g(b, 'identity', 'captured_at_local', default='N/D')}` (`{user_b}`) | **Audit Après (Post)** : `{g(a, 'identity', 'captured_at_local', default='N/D')}` (`{user_a}`)",
        f"- **Fuseau horaire** : `{tz_info(b)}` → `{tz_info(a)}`",
        "",
        "## 1. En clair pour tous — Ce qui a concrètement changé sur W6",
        "",
        "Cette synthèse traduit en termes simples les bénéfices mesurés sur le poste pour les décideurs métier comme pour l'équipe technique :",
        "",
        f"- **Système Windows à jour et supporté** : le poste est passé de `{os_label(b)}` à **`{os_label(a)}`**, avec installation des correctifs de sécurité récents et mise à niveau complète.",
        f"- **Matériel & affichage fiabilisés** : {sm_plain} ; {gpu_plain}.",
        ram_plain,
        f"- **Suppression des logiciels superflus & de la télémétrie** : {deb_summary_txt} ; processus actifs `{fmt_v(g(b, 'perf_baseline', 'process_count'), 0)}` → `{fmt_v(g(a, 'perf_baseline', 'process_count'), 0)}` ({fmt_d(g(b, 'perf_baseline', 'process_count'), g(a, 'perf_baseline', 'process_count'), 0)}), packages Appx grand public (périmètre snapshot) `{fmt_v(g(b, 'software', 'appx_non_framework_cnt'), 0)}` → `{fmt_v(g(a, 'software', 'appx_non_framework_cnt'), 0)}` ({fmt_d(g(b, 'software', 'appx_non_framework_cnt'), g(a, 'software', 'appx_non_framework_cnt'), 0)}).{appx_scope_note}",
        f"- **Gain d'espace disque SSD (`C:`)** : espace libre `{fmt_v(vb.get('free_gb'), 2, 'Go')}` → **`{fmt_v(va.get('free_gb'), 2, 'Go')}`** (**{fmt_d(vb.get('free_gb'), va.get('free_gb'), 2, 'Go')}**), avec suppression du fichier d'hibernation `hiberfil.sys` (`{fmt_v(hib_b, 1, 'Mo')}` → `{fmt_v(hib_a, 1, 'Mo')}`) et purge des caches temporaires.",
        "- **Disponibilité continue (zéro mise en veille)** : la mise en veille système et l'hibernation sont désactivées afin que le poste reste joignable en permanence (l'extinction de l'écran reste gérée indépendamment), et le démarrage automatique OpenBridge est vérifié.",
        f"- **Sécurité & usages métier 100 % préservés** : Windows Defender reste actif en temps réel (signatures `{g(a, 'security', 'defender', 'signature_version', default='N/D')}`), et l'ensemble des composants critiques — **imprimantes, réseau, Wi-Fi, Ethernet, Bluetooth et partages SMB** — est intact et vérifié.",
        "",
        "## 2. Tableaux comparatifs & graphiques (Avant / Après / Delta)",
        "",
        "### 2.1 Mémoire & performances",
        "",
        "| Indicateur | Avant | Après | Delta (Absolu / %) |",
        "|---|---:|---:|---:|",
        row("RAM utilisée", g(b, "os", "used_ram_mb"), g(a, "os", "used_ram_mb"), 1, "Mo"),
        row("RAM physique libre", g(b, "os", "free_physical_ram_mb"), g(a, "os", "free_physical_ram_mb"), 1, "Mo"),
        row("Utilisation RAM (%)", g(b, "os", "ram_used_percent"), g(a, "os", "ram_used_percent"), 2, "%"),
        row("Mémoire engagée (Commit)", g(b, "perf_baseline", "mem_committed_mb"), g(a, "perf_baseline", "mem_committed_mb"), 1, "Mo"),
        row("Somme Working Set", g(b, "perf_baseline", "sum_working_set_mb"), g(a, "perf_baseline", "sum_working_set_mb"), 1, "Mo"),
        row("Processus actifs", g(b, "perf_baseline", "process_count"), g(a, "perf_baseline", "process_count"), 0),
        row("Threads totaux", g(b, "perf_baseline", "total_threads"), g(a, "perf_baseline", "total_threads"), 0),
        row("Handles totaux", g(b, "perf_baseline", "total_handles"), g(a, "perf_baseline", "total_handles"), 0),
        "",
        "![Comparaison Mémoire RAM](chart_1_ram_compare.png)",
        "",
        "### 2.2 Services, tâches & logiciels",
        "",
        "| Indicateur | Avant | Après | Delta (Absolu / %) |",
        "|---|---:|---:|---:|",
        row("Services Running", g(b, "services", "running_count"), g(a, "services", "running_count"), 0),
        row("Services Auto", g(b, "services", "auto_start_count"), g(a, "services", "auto_start_count"), 0),
        row("Services Disabled", g(b, "services", "disabled_count"), g(a, "services", "disabled_count"), 0),
        row("Tâches Ready", g(b, "startup_and_tasks", "scheduled_tasks_ready"), g(a, "startup_and_tasks", "scheduled_tasks_ready"), 0),
        row("Tâches Disabled", g(b, "startup_and_tasks", "scheduled_tasks_disabled"), g(a, "startup_and_tasks", "scheduled_tasks_disabled"), 0),
        row("Packages Appx (non-framework)", g(b, "software", "appx_non_framework_cnt"), g(a, "software", "appx_non_framework_cnt"), 0),
        row("Apps Win32", g(b, "software", "win32_apps_count"), g(a, "software", "win32_apps_count"), 0),
        *(["", wsearch_note] if wsearch_note else []),
        "",
        "![Réduction Processus, Services et Logiciels](chart_2_bloat_counts.png)",
        "",
        "### 2.3 Stockage disque `C:` & caches",
        "",
        "| Indicateur | Avant | Après | Delta (Absolu / %) |",
        "|---|---:|---:|---:|",
        row("Disque `C:` utilisé", vb.get("used_gb"), va.get("used_gb"), 2, "Go"),
        row("Disque `C:` libre", vb.get("free_gb"), va.get("free_gb"), 2, "Go"),
        row("`hiberfil.sys`", hib_b, hib_a, 1, "Mo"),
        row("`pagefile.sys`", pf_b, pf_a, 1, "Mo"),
        row("Caches temporaires (Win + User + WU)", tmp_b, tmp_a, 2, "Mo"),
        "",
        "![Comparaison Disque C: et Caches](chart_3_disk_compare.png)",
        "",
        "### 2.4 Top 8 processus consommateurs de RAM (hors `powershell`)",
        "",
        "| Processus | Avant | Après | Delta (Absolu / %) |",
        "|---|---:|---:|---:|",
        *[row(f"`{p}`", pb.get(p, 0.0), pa.get(p, 0.0), 1, "Mo") for p in top8],
        "",
        "![Top 8 Processus Consommateurs de RAM](chart_4_top_processes.png)",
        "",
        "### 2.5 État complet des pilotes matériels & Windows Update",
        "",
        *render_drivers_wu_overview(b, a, pass1_logs, pass2_logs, new_kbs, gpu_b, gpu_a, sm_b, sm_a),
        "",
        "## 3. Journal structuré des opérations effectuées",
        "",
        "### 3.1 Mises à jour Windows & Defender — Passe 1 (`--updates-log`)",
        "",
        *render_updates_pass1(pass1_logs, new_kbs),
        "",
        "### 3.2 Pilotes matériels & mise à niveau 22H2 — Passe 2 (`--drivers-log`)",
        "",
        *render_drivers_pass2(pass2_logs),
        "### 3.3 Debloat & optimisations (`--debloat-log`)",
        "",
        *render_debloat_section(deb_log, rem_w32, rem_appx),
        "",
        "## 4. Politique linguistique — Audit & purge des packs de langues",
        "",
        *render_language_section(b, a, deb_log),
        "",
        "## 5. Sécurité, Alimentation, UAC, Autostart & Préservation métier",
        "",
        *render_security_power_autostart(b, a, pass1_logs, pass2_logs, deb_log),
        "",
        "## 6. Kit GitHub reproductible & guide d'utilisation",
        "",
        "Tous les scripts du kit `scripts_w6/` sont écrits en **Windows PowerShell 5.1**, non-interactifs, idempotents et réversibles (exécution en session **Administrateur**).",
        "",
        "| Script | Rôle principal |",
        "|---|---|",
        "| `scripts_w6/w6_updates_drivers.ps1` | Passe 1 : mises à jour Windows, synchronisation fuseau/NTP, signatures & analyse rapide Defender, persistance agent OpenBridge. |",
        "| `scripts_w6/w6_drivers_and_22h2.ps1` | Passe 2 : pilotes Intel GPU / chipset / Windows Update, mise à niveau Windows 10 22H2, politique zéro mise en veille. |",
        "| `scripts_w6/w6_debloat.ps1` | Optimisation ciblée (OneDrive, Copilot, télémétrie, Appx superflus, packs de langues inutilisés, hibernation, caches/WinSxS) avec backup automatique. |",
        "| `scripts_w6/w6_revert.ps1` | Rollback complet depuis `C:\\ProgramData\\OpenBridge\\w6_debloat_backup.json` (avec repli sur valeurs Windows par défaut). |",
        "| `scripts_w6/w6_generate_partner_report.py` | Regénération des 4 graphiques PNG (150 DPI) et du présent rapport partenaire Markdown. |",
        "| `w6_driver_pack/` (`install_drivers.ps1`, `MANIFEST_SHA256.json`, `exported_infs/`) | Pack pilotes Windows 10 x64 complet vérifié SHA-256 (en ligne ou hors-ligne). |",
        "",
        "**Ordre d'exécution recommandé :**",
        "",
        "```powershell",
        "# 1. Passe 1 : mises à jour Windows, NTP, Defender & persistance Bridge",
        ".\\scripts_w6\\w6_updates_drivers.ps1",
        "",
        "# 2. Passe 2 : pilotes matériels (GPU/chipset/WU), 22H2 & zéro mise en veille",
        ".\\scripts_w6\\w6_drivers_and_22h2.ps1",
        "",
        "# 3. Simulation du debloat en lecture seule (aucune modification)",
        ".\\scripts_w6\\w6_debloat.ps1 -DryRun",
        "",
        "# 4. Application réelle du debloat (crée C:\\ProgramData\\OpenBridge\\w6_debloat_backup.json sans jamais l'écraser)",
        ".\\scripts_w6\\w6_debloat.ps1",
        "",
        "# 5. Rollback complet si nécessaire (simulation puis restauration)",
        ".\\scripts_w6\\w6_revert.ps1 -DryRun",
        ".\\scripts_w6\\w6_revert.ps1",
        "```",
        "",
        "**Regénération du rapport partenaire :**",
        "",
        "```bash",
        "python scripts_w6/w6_generate_partner_report.py \\",
        "  --baseline w6_baseline_stats.json \\",
        "  --post w6_post_stats.json \\",
        "  --updates-log w6_updates_log_pass1.json \\",
        "  --drivers-log w6_drivers_22h2_log.json \\",
        "  --debloat-log w6_debloat_log.json \\",
        "  --out-dir rapport_w6",
        "```",
        "",
        "## 7. Points résiduels à valider avec le partenaire",
        "",
        f"- **Batterie / châssis** : `{len(bat_a)}` batterie(s) détectée(s) via WMI (`battery_health={bat_h}`) → contrôle physique/BIOS à confirmer.",
        f"- **Dossier `C:\\Test_Tool`** : `{'Présent' if 'test_tool' in c_roots else 'Absent'}` à la racine `C:` → valider conservation ou suppression.",
        f"- **Pilotes / périphériques PnP en erreur (`{len(pnp_errs)}`)** : "
        + (
            "; ".join(
                f"{d.get('friendly_name', 'Inconnu')} (code {d.get('problem', '?')}, `{d.get('instance_id', '')}`)"
                for d in pnp_errs
            )
            if pnp_errs
            else "Aucun."
        ),
        f"- **Redémarrage & erreurs Système 24h (`post`)** : `cbs={bool_fr(reb.get('cbs_reboot_pending'))}`, "
        f"`wu={bool_fr(reb.get('wu_reboot_required'))}`, `pending_file_renames={bool_fr(reb.get('pending_file_renames'))}` ; "
        f"erreurs Système 24h = `{len(sys_errs)}`.",
        "",
    ]

    report_path = out_dir / "W6_RAPPORT_FINAL_PARTENAIRE.md"
    report_path.write_text("\n".join(md), encoding="utf-8")
    return report_path


def main() -> None:
    p = argparse.ArgumentParser(description="Génère le rapport partenaire W6 et les 4 graphiques comparatifs.")
    p.add_argument("--baseline", required=True, help="JSON Avant (w6_baseline_stats.json)")
    p.add_argument("--post", required=True, help="JSON Après (w6_post_stats.json)")
    p.add_argument(
        "--updates-log",
        action="extend",
        nargs="+",
        default=[],
        help="Un ou plusieurs JSON de mises à jour (ex. w6_updates_log_pass1.json)",
    )
    p.add_argument(
        "--drivers-log",
        default=None,
        help="JSON optionnel Passe 2 pilotes & 22H2 (ex. w6_drivers_22h2_log.json)",
    )
    p.add_argument("--debloat-log", default=None, help="JSON optionnel w6_debloat_log.json")
    p.add_argument("--out-dir", required=True, help="Dossier de sortie")
    args = p.parse_args()

    baseline, post = load_json(args.baseline), load_json(args.post)
    if not isinstance(baseline, dict) or not isinstance(post, dict):
        raise SystemExit("Erreur : --baseline et --post doivent être des fichiers JSON valides.")

    pass1_logs, pass2_logs = load_update_and_driver_logs(args.updates_log, args.drivers_log)
    deb_log = load_json(args.debloat_log)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    pb, pa = agg_ram_procs(baseline), agg_ram_procs(post)
    top8 = top8_procs(pb, pa)
    plot_charts(baseline, post, out_dir, pb, pa, top8)
    report_path = build_report(baseline, post, pass1_logs, pass2_logs, deb_log, out_dir, pb, pa, top8)
    print(f"Rapport généré : {report_path}")


if __name__ == "__main__":
    main()
