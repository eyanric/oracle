"""
Async MCP stdio client for the pob-mcp server.

Spawns one or more pob-mcp Node.js processes, writes PoB XML files to a
shared temp directory, and issues MCP tool calls over the newline-delimited
JSON-RPC 2.0 stdio transport (SDK v1.x wire format).

Typical usage — single client:

    async with PoBMCPClient() as client:
        data = await client.get_full_analysis(xml_content, character_name)

Typical usage — pool for concurrent builds:

    async with PoBMCPClientPool(size=4) as pool:
        tasks = [pool.get_full_analysis(b.pob_xml, b.character_name) for b in builds]
        results = await asyncio.gather(*tasks)
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import shutil
import tempfile
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Optional, TypedDict

log = logging.getLogger(__name__)

# pob-mcp entry point: oracle/parsers/pob_mcp_client.py → project_root/pob-mcp/build/index.js
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_DEFAULT_POB_MCP_JS = _PROJECT_ROOT / "pob-mcp" / "build" / "index.js"

_MCP_PROTOCOL_VERSION = "2024-11-05"
_IO_TIMEOUT = 45.0      # seconds to wait for a single tool response
_READY_TIMEOUT = 20.0   # seconds to wait for server startup


# ── Data model returned by get_full_analysis ─────────────────────────────────

class MCPBuildData(TypedDict, total=False):
    """All structured data extracted from a single pob-mcp analyze_build call."""
    # Numerical stats — same names as PoB PlayerStat elements
    stats: dict[str, float]
    # Build identity
    class_name: str
    ascendancy_name: str
    level: int
    # Main skill chain
    main_skill: str
    support_gems: list[str]
    # Passive tree
    keystones: list[str]
    ascendancy_nodes: list[str]
    total_passive_points: int
    available_passive_points: int
    tree_efficiency: float          # 0.0–1.0 (Pathing Efficiency %)
    # Build validation
    validation_score: float         # 0.0–10.0 from pob-mcp
    validation_issues: list[str]    # critical issue titles
    validation_warnings: list[str]  # warning titles
    recommendations: list[str]      # recommendation titles
    # Raw text (for debugging / re-parse)
    raw_analysis: str


# ── Errors ────────────────────────────────────────────────────────────────────

class MCPError(Exception):
    """Raised when the MCP server returns an error or cannot be reached."""


# ── Node discovery ────────────────────────────────────────────────────────────

def _find_node() -> str:
    """Return path to the Node.js executable, or raise MCPError."""
    found = shutil.which("node") or shutil.which("node.exe")
    if found:
        return found
    # Windows nvm4w fallback
    nvm_path = Path(os.environ.get("NVM_HOME", r"C:\nvm4w\nodejs")) / "node.EXE"
    if nvm_path.exists():
        return str(nvm_path)
    raise MCPError("Node.js not found. Ensure `node` is on PATH or set NVM_HOME.")


# ── Single client ─────────────────────────────────────────────────────────────

class PoBMCPClient:
    """
    Persistent MCP stdio client wrapping one pob-mcp Node.js server process.

    Lifecycle: use as an async context manager. The Node process is started
    once and reused for all builds assigned to this client instance.
    """

    def __init__(
        self,
        pob_mcp_js: Optional[Path] = None,
        node_cmd: Optional[str] = None,
    ) -> None:
        self._pob_mcp_js = pob_mcp_js or _DEFAULT_POB_MCP_JS
        self._node_cmd = node_cmd
        self._proc: Optional[asyncio.subprocess.Process] = None
        self._tmpdir: Optional[tempfile.TemporaryDirectory] = None
        self._msg_id = 0
        self._initialized = False
        self._lock = asyncio.Lock()

    # ── Context manager ───────────────────────────────────────────────────────

    async def __aenter__(self) -> "PoBMCPClient":
        await self.start()
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self.stop()

    # ── Lifecycle ─────────────────────────────────────────────────────────────

    async def start(self) -> None:
        """Spawn the pob-mcp Node process and complete the MCP handshake."""
        if not self._pob_mcp_js.exists():
            raise MCPError(
                f"pob-mcp entry point not found: {self._pob_mcp_js}\n"
                "Run `npm install && npm run build` inside pob-mcp/."
            )
        node = self._node_cmd or _find_node()
        self._tmpdir = tempfile.TemporaryDirectory(prefix="oracle_pob_")
        env = {
            **os.environ,
            "POB_DIRECTORY": self._tmpdir.name,
            "POE_TRADE_ENABLED": "false",
            "POB_LUA_ENABLED": "false",
        }
        log.debug("Starting pob-mcp: %s %s", node, self._pob_mcp_js)
        self._proc = await asyncio.create_subprocess_exec(
            node,
            str(self._pob_mcp_js),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,   # captured to detect ready signal
            env=env,
        )
        await self._handshake()
        # Drain stderr after handshake to prevent pipe-buffer deadlock
        asyncio.ensure_future(self._drain_stderr())

    async def stop(self) -> None:
        """Shut down the Node process and clean up temp directory."""
        if self._proc:
            try:
                if self._proc.stdin:
                    self._proc.stdin.close()
                await asyncio.wait_for(self._proc.wait(), timeout=5.0)
            except Exception:
                with _suppress(Exception):
                    self._proc.kill()
            self._proc = None
        if self._tmpdir:
            with _suppress(Exception):
                self._tmpdir.cleanup()
            self._tmpdir = None
        self._initialized = False

    # ── Public API ────────────────────────────────────────────────────────────

    async def get_full_analysis(
        self, xml_content: str, character_name: str = "build"
    ) -> MCPBuildData:
        """
        Write xml_content to the temp dir and call analyze_build once.

        The analyze_build response contains both numerical stats and structural
        data (keystones, validation, tree info), so a single call is sufficient.
        Returns a fully populated MCPBuildData dict.
        """
        fname = self._write_xml(xml_content, character_name)
        text = await self._call_tool("analyze_build", {"build_name": fname})
        data = _parse_analyze_text(text)
        data["raw_analysis"] = text
        return data

    # Kept for direct use / backwards compatibility
    async def get_build_stats_from_xml(
        self, xml_content: str, character_name: str = "build"
    ) -> dict[str, float]:
        fname = self._write_xml(xml_content, character_name)
        text = await self._call_tool("get_build_stats", {"build_name": fname})
        return _parse_stat_lines(text)

    async def analyze_build_from_xml(
        self, xml_content: str, character_name: str = "build"
    ) -> str:
        fname = self._write_xml(xml_content, character_name)
        return await self._call_tool("analyze_build", {"build_name": fname})

    # ── Internal helpers ──────────────────────────────────────────────────────

    def _next_id(self) -> int:
        self._msg_id += 1
        return self._msg_id

    def _write_xml(self, xml_content: str, character_name: str) -> str:
        """Write xml_content to the temp dir with a sanitised unique filename."""
        if not self._tmpdir:
            raise MCPError("pob-mcp client not started")
        safe = "".join(
            c if c.isalnum() or c in "-_" else "_"
            for c in character_name[:60]
        )
        fname = f"{safe}_{uuid.uuid4().hex[:8]}.xml"
        (Path(self._tmpdir.name) / fname).write_text(xml_content, encoding="utf-8")
        return fname

    async def _drain_stderr(self) -> None:
        """Background task: drain stderr to prevent pipe-buffer deadlock."""
        if not self._proc or not self._proc.stderr:
            return
        try:
            while True:
                line = await self._proc.stderr.readline()
                if not line:
                    break
                log.debug(
                    "pob-mcp: %s",
                    line.decode("utf-8", errors="replace").rstrip(),
                )
        except Exception:
            pass

    async def _wait_for_ready(self) -> None:
        """Read stderr until the pob-mcp server reports it is running."""
        if not self._proc or not self._proc.stderr:
            return
        deadline = asyncio.get_event_loop().time() + _READY_TIMEOUT
        while True:
            remaining = deadline - asyncio.get_event_loop().time()
            if remaining <= 0:
                raise MCPError("pob-mcp did not become ready within timeout")
            try:
                line = await asyncio.wait_for(
                    self._proc.stderr.readline(), timeout=remaining
                )
            except asyncio.TimeoutError:
                raise MCPError("pob-mcp did not become ready within timeout")
            if not line:
                raise MCPError("pob-mcp exited before becoming ready")
            text = line.decode("utf-8", errors="replace").rstrip()
            log.debug("pob-mcp stderr: %s", text)
            if "running on stdio" in text.lower():
                return

    async def _send_raw(self, message: dict) -> None:
        """Send one newline-delimited JSON-RPC message (SDK v1.x wire format)."""
        if not self._proc or not self._proc.stdin:
            raise MCPError("pob-mcp process is not running")
        data = json.dumps(message).encode("utf-8") + b"\n"
        self._proc.stdin.write(data)
        await self._proc.stdin.drain()

    async def _recv_raw(self) -> dict:
        """Read one newline-delimited JSON-RPC message from stdout."""
        if not self._proc or not self._proc.stdout:
            raise MCPError("pob-mcp process is not running")
        line = await asyncio.wait_for(
            self._proc.stdout.readline(), timeout=_IO_TIMEOUT
        )
        if not line:
            raise MCPError("pob-mcp server closed stdout unexpectedly")
        return json.loads(line.rstrip(b"\r\n"))

    async def _call_jsonrpc(self, method: str, params: dict) -> Any:
        """Send a JSON-RPC request and return its result (skips notifications)."""
        async with self._lock:
            msg_id = self._next_id()
            await self._send_raw({
                "jsonrpc": "2.0",
                "id": msg_id,
                "method": method,
                "params": params,
            })
            while True:
                msg = await self._recv_raw()
                if msg.get("id") == msg_id:
                    if "error" in msg:
                        raise MCPError(
                            f"MCP server error [{method}]: {msg['error']}"
                        )
                    return msg.get("result")
                # Discard notifications and responses for other ids

    async def _handshake(self) -> None:
        """Wait for server readiness then perform the MCP initialize handshake."""
        await self._wait_for_ready()
        await self._call_jsonrpc("initialize", {
            "protocolVersion": _MCP_PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "oracle", "version": "1.0"},
        })
        # notifications/initialized has no id — send outside the lock
        if self._proc and self._proc.stdin:
            notif = (
                json.dumps({
                    "jsonrpc": "2.0",
                    "method": "notifications/initialized",
                    "params": {},
                }).encode("utf-8") + b"\n"
            )
            self._proc.stdin.write(notif)
            await self._proc.stdin.drain()
        self._initialized = True
        log.debug("pob-mcp handshake complete")

    async def _call_tool(self, tool_name: str, arguments: dict) -> str:
        """Call an MCP tool and return the first text content block."""
        result = await self._call_jsonrpc("tools/call", {
            "name": tool_name,
            "arguments": arguments,
        })
        if not result:
            return ""
        for item in result.get("content", []):
            if isinstance(item, dict) and item.get("type") == "text":
                return item.get("text", "")
        return ""


# ── Client pool for concurrent builds ────────────────────────────────────────

class PoBMCPClientPool:
    """
    Pool of N concurrent PoBMCPClient instances.

    Distributes builds across clients so they can be processed in parallel.
    For 100 builds with pool_size=4, throughput is ~4× vs a single client.

    Usage:

        async with PoBMCPClientPool(size=4) as pool:
            tasks = [pool.get_full_analysis(b.pob_xml, b.character_name) for b in builds]
            results = await asyncio.gather(*tasks)
    """

    def __init__(
        self,
        size: int = 4,
        pob_mcp_js: Optional[Path] = None,
        node_cmd: Optional[str] = None,
    ) -> None:
        self._size = size
        self._pob_mcp_js = pob_mcp_js
        self._node_cmd = node_cmd
        self._clients: list[PoBMCPClient] = []
        self._queue: asyncio.Queue[PoBMCPClient] = asyncio.Queue()

    async def __aenter__(self) -> "PoBMCPClientPool":
        self._clients = [
            PoBMCPClient(pob_mcp_js=self._pob_mcp_js, node_cmd=self._node_cmd)
            for _ in range(self._size)
        ]
        # Start all clients concurrently — they each wait for their own server
        await asyncio.gather(*(c.start() for c in self._clients))
        for c in self._clients:
            await self._queue.put(c)
        log.debug("pob-mcp pool ready with %d clients", self._size)
        return self

    async def __aexit__(self, *_: Any) -> None:
        await asyncio.gather(*(c.stop() for c in self._clients), return_exceptions=True)
        self._clients = []

    @asynccontextmanager
    async def acquire(self):  # type: ignore[return]
        """Acquire an idle client from the pool (blocks if all are busy)."""
        client = await self._queue.get()
        try:
            yield client
        finally:
            await self._queue.put(client)

    async def get_full_analysis(
        self, xml_content: str, character_name: str = "build"
    ) -> MCPBuildData:
        """Get full analysis using an available pooled client."""
        async with self.acquire() as client:
            return await client.get_full_analysis(xml_content, character_name)


# ── Text parsing ──────────────────────────────────────────────────────────────

def _parse_analyze_text(text: str) -> MCPBuildData:
    """
    Parse the rich text output of pob-mcp's analyze_build tool into structured data.

    Extracts: stats, class/ascendancy, main skill chain, keystones,
    ascendancy nodes, tree efficiency, and validation results.
    """
    data: MCPBuildData = {}
    lines = text.splitlines()

    # ── Header: Class / Ascendancy / Level ────────────────────────────────────
    for line in lines:
        s = line.strip()
        m = re.match(r"^Class:\s*(.+)", s)
        if m:
            data["class_name"] = m.group(1).strip()
        m = re.match(r"^Ascendancy:\s*(.+)", s)
        if m:
            data["ascendancy_name"] = m.group(1).strip()
        m = re.match(r"^Level:\s*(\d+)", s)
        if m:
            data["level"] = int(m.group(1))

    # ── Stats section ─────────────────────────────────────────────────────────
    stats: dict[str, float] = {}
    in_stats = False
    for line in lines:
        s = line.strip()
        if s == "=== Stats ===":
            in_stats = True
            continue
        if in_stats:
            if s.startswith("==="):
                in_stats = False
            elif ":" in s:
                key, _, val = s.partition(":")
                try:
                    stats[key.strip()] = float(val.strip())
                except ValueError:
                    pass
    if stats:
        data["stats"] = stats

    # ── Skills section: extract main skill + support chain ────────────────────
    in_skills = False
    for line in lines:
        s = line.strip()
        if s == "=== Skills ===":
            in_skills = True
            continue
        if in_skills:
            if s.startswith("==="):
                break
            # First non-empty, non-"No skills" line is the main skill chain
            if s and not s.lower().startswith("no "):
                parts = [p.strip() for p in s.split(" - ")]
                if parts:
                    data["main_skill"] = re.sub(r"\s*\(\d+/\d+\)\s*$", "", parts[0]).strip()
                    data["support_gems"] = [
                        re.sub(r"\s*\(\d+/\d+\)\s*$", "", p).strip()
                        for p in parts[1:]
                        if p.strip()
                    ]
                break

    # ── Passive Tree section ──────────────────────────────────────────────────
    in_tree = False
    in_keystones = False
    in_asc_nodes = False
    keystones: list[str] = []
    asc_nodes: list[str] = []

    for line in lines:
        s = line.strip()
        if s == "=== Passive Tree ===":
            in_tree = True
            continue
        if not in_tree:
            continue
        # Exit when we hit the next top-level section
        if s.startswith("===") and s != "=== Passive Tree ===":
            break

        m = re.match(r"Total Points:\s*(\d+)\s*/\s*(\d+)", s)
        if m:
            data["total_passive_points"] = int(m.group(1))
            data["available_passive_points"] = int(m.group(2))

        m = re.match(r"Pathing Efficiency:\s*(\d+)%", s)
        if m:
            data["tree_efficiency"] = float(m.group(1)) / 100.0

        # Ascendancy sub-section header
        if re.match(r"=== Ascendancy:", s):
            in_asc_nodes = True
            in_keystones = False
            continue

        # Keystone sub-section header
        if re.match(r"Allocated Keystones \(\d+\):", s):
            in_keystones = True
            in_asc_nodes = False
            continue

        if in_asc_nodes and s.startswith("- "):
            asc_nodes.append(s[2:].split(":")[0].strip())
        elif in_keystones and s.startswith("- "):
            keystones.append(s[2:].split(":")[0].strip())
        elif s and not s.startswith("-"):
            # Non-list line resets section tracking
            in_keystones = False
            in_asc_nodes = False

    data["keystones"] = keystones
    data["ascendancy_nodes"] = asc_nodes

    # ── Build Validation section ──────────────────────────────────────────────
    in_validation = False
    issues: list[str] = []
    warnings: list[str] = []
    recs: list[str] = []

    for line in lines:
        s = line.strip()
        if s == "=== Build Validation Report ===":
            in_validation = True
            continue
        if not in_validation:
            continue

        m = re.match(r"Overall Score:\s*([\d.]+)/10", s)
        if m:
            data["validation_score"] = float(m.group(1))

        # ❌ Critical issues (U+274C)
        if s.startswith("\u274c "):
            issues.append(s[2:].strip())
        # ⚠️ Warnings (U+26A0 + optional U+FE0F variation selector)
        elif s.startswith("\u26a0"):
            warnings.append(s.lstrip("\u26a0\ufe0f ").strip())
        # 💡 Recommendations (U+1F4A1)
        elif s.startswith("\U0001f4a1 "):
            recs.append(s[2:].strip())

    data["validation_issues"] = issues
    data["validation_warnings"] = warnings
    data["recommendations"] = recs

    return data


def _parse_stat_lines(text: str) -> dict[str, float]:
    """
    Parse the line-based stat dump from pob-mcp's get_build_stats response.
    Each line looks like ``Life: 5342`` or ``TotalDPS: 1234567.89``.
    """
    result: dict[str, float] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("===") or line.startswith("#"):
            continue
        if ":" in line:
            key, _, val = line.partition(":")
            try:
                result[key.strip()] = float(val.strip())
            except ValueError:
                pass
    return result


# ── Utilities ─────────────────────────────────────────────────────────────────

class _suppress:
    """Minimal contextlib.suppress clone."""
    def __init__(self, *exc: type) -> None:
        self._exc = exc

    def __enter__(self) -> "_suppress":
        return self

    def __exit__(self, exc_type: Any, *_: Any) -> bool:
        return exc_type is not None and issubclass(exc_type, self._exc)
