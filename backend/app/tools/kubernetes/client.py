"""A short-lived read-only Kubernetes MCP session for the disposable kind lab."""
import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
import json
import logging
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
import yaml

from app.core.config import ROOT
from .observations import CLUSTER, CONDITION, NAMESPACE, containers, event_reasons, pull_signals

READER = Path.home() / ".local/share/opspilot-lab/reader.conf"
SERVER = ROOT / "backend/node_modules/.bin/kubernetes-mcp-server"
CONTEXT = "kind-opspilot-lab"
IDENTITY = "opspilot-monitor"
PODS, EVENTS = "pods_list_in_namespace", "events_list"


def _reader(path, identity=IDENTITY):
    """Reject ambient, multi-context, admin and plugin-based credentials."""
    config = yaml.safe_load(path.read_bytes())
    cluster, = config["clusters"]
    context, = config["contexts"]
    user, = config["users"]
    endpoint = cluster["cluster"]
    if (config["current-context"] != CONTEXT or cluster["name"] != CONTEXT
            or context["name"] != CONTEXT or context["context"] != {
                "namespace": NAMESPACE, "cluster": CONTEXT, "user": identity}
            or set(endpoint) != {"server", "certificate-authority-data"}
            or not re.fullmatch(r"https://127\.0\.0\.1:[0-9]{1,5}", endpoint["server"])
            or not endpoint["certificate-authority-data"] or user["name"] != identity
            or set(user["user"]) != {"token"} or not user["user"]["token"]):
        raise ValueError("Expected the dedicated loopback lab reader")
    return config


async def _pods(session):
    tools = await session.list_tools()
    if {t.name for t in tools.tools} != {PODS, EVENTS} or tools.nextCursor:
        raise ValueError("Unexpected MCP tool set")
    result = await session.call_tool(PODS, {"namespace": NAMESPACE})
    if result.isError:
        raise ValueError("Kubernetes pod status unavailable")
    # The structured table omits container states. Use the full YAML list.
    rows = result.structuredContent["items"]
    pods = yaml.safe_load(result.content[0].text)
    if not isinstance(pods, list) or not isinstance(rows, list) or len(pods) != len(rows):
        raise ValueError("Incomplete MCP pod response")
    return containers(pods)


async def _events(session, item):
    result = await session.call_tool(EVENTS, {
        "namespace": NAMESPACE, "fieldSelector": f"involvedObject.uid={item.uid}"})
    if result.isError:
        return None
    rows = result.structuredContent["items"]
    reasons = event_reasons(item.pod, rows)
    return reasons, rows


def _signals(item, rows):
    signals = set(item.signals)
    for row in rows:
        text = row.get("Message") or ""
        if row["Reason"] == "Failed" and item.image and f'"{item.image}"' in text:
            signals.update(pull_signals(text, item.image))
    return tuple(sorted(signals))


async def observe(session):
    """Read the lab snapshot. Never pass raw MCP content or errors to triage."""
    observed = await _pods(session)
    evidence = {}
    events = {}
    for index, item in enumerate(observed):
        if item.state != CONDITION:
            continue
        if item.uid not in events:
            events[item.uid] = await _events(session, item)
        result = events[item.uid]
        if result is None:
            logging.warning("Pod events unavailable. Using current container status only.")
            evidence[item.uid] = []
            continue
        evidence[item.uid] = result[0]
        observed[index] = replace(item, signals=_signals(item, result[1]))
    return observed, evidence


@asynccontextmanager
async def _session():
    with TemporaryDirectory(prefix="opspilot-mcp-") as directory, open(os.devnull, "w") as errors:
        # Pin a validated snapshot so a context change cannot redirect a running scan.
        reader = Path(directory) / "reader.json"
        reader.write_text(json.dumps(_reader(READER)))
        config = Path(directory) / "config.toml"
        config.write_text(f'kubeconfig = {json.dumps(str(reader))}\n'
                          'read_only = true\nlist_output = "yaml"\n'
                          f'enabled_tools = ["{PODS}", "{EVENTS}"]\n')
        server = StdioServerParameters(command=str(SERVER), args=["--config", str(config)])
        async with asyncio.timeout(20), stdio_client(server, errlog=errors) as streams:
            async with ClientSession(*streams) as session:
                await session.initialize()
                yield session


async def collect():
    async with _session() as session:
        return await observe(session)


async def pod_status():
    """Read fresh container state with the monitoring identity, even during verification."""
    async with _session() as session:
        return await _pods(session)


async def inspect_failure(alert):
    """Recheck the exact active container before using more detailed event evidence."""
    if (alert["cluster_id"], alert["environment"], alert["namespace"]) != (CLUSTER, "dev", NAMESPACE):
        raise ValueError("Target outside the lab")
    async with _session() as session:
        items = await _pods(session)
        match = [c for c in items if (c.uid, c.pod, c.name, c.image) == (
            alert["pod_uid"], alert["pod"], alert["container"], alert["image"])]
        if len(match) != 1 or match[0].state not in {CONDITION, "ErrImagePull"}:
            return None
        item = match[0]
        events = await _events(session, item)
        if events is None:
            raise RuntimeError("Pod events unavailable")
        return list(_signals(item, events[1]))
