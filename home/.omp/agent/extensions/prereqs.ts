// prereqs: session-start OMP prerequisite check and /prereqs commands.
//
// Consumes setup-omp (Task 3): `--check --json` for state, `--yes --only <id>`
// for confirmed installs. Never installs at session start — it only notifies.
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";

interface CheckItem {
    id: string;
    section: string;
    name: string;
    state: "satisfied" | "missing" | "mismatched";
    detail: string;
}

interface CheckList {
    results: CheckItem[];
    summary: { satisfied: number; missing: number; mismatched: number };
}

const SETUP_OMP = "setup-omp";

async function runCheck(pi: ExtensionAPI, ctx: ExtensionContext): Promise<CheckList | undefined> {
    // Login shells may not be involved; setup-omp is on ~/.local/bin which the
    // omp process may not have on PATH (e.g. launched from a GUI launcher),
    // so resolve through a login shell that sources the user profile.
    const res = await pi.exec("/bin/sh", ["-lc", `${SETUP_OMP} --check --json`], {
        cwd: ctx.cwd,
        timeout: 120_000,
    });
    if (res.code !== 0) {
        console.log(`[prereqs] check failed: ${(res.stderr || res.stdout).trim()}`);
        return undefined;
    }
    try {
        return JSON.parse(res.stdout) as CheckList;
    } catch (err) {
        console.log(`[prereqs] check output unparsable: ${err}`);
        return undefined;
    }
}

function fmtTable(list: CheckList): string {
    const width = Math.max(10, ...list.results.map((r) => r.id.length));
    const lines = list.results.map(
        (r) => `${r.id.padEnd(width)}  ${r.state.padEnd(11)}  ${r.detail}`,
    );
    const s = list.summary;
    lines.push("");
    lines.push(
        `summary: ${s.satisfied} satisfied, ${s.missing} missing, ${s.mismatched} mismatched`,
    );
    return lines.join("\n");
}

function report(ctx: ExtensionContext, text: string): void {
    // console.log lands in the omp log file in every mode (the smoke tests
    // grep it); the notify surface additionally surfaces in interactive TUI.
    console.log(`[prereqs] ${text}`);
    if (ctx.hasUI) ctx.ui.notify(text, "info");
}

export default function (pi: ExtensionAPI) {
    pi.on("session_start", async (_event, ctx) => {
        // Headless runs (print/json/rpc: pi -p, subagent dispatches) must not
        // pop UI; notify below is TUI-only, the log line is emitted in every
        // mode. This pi version has no agent.kind member, so ctx.mode is the
        // available subagent guard.
        const list = await runCheck(pi, ctx);
        if (!list) return;
        const { missing, mismatched } = list.summary;
        if (missing + mismatched === 0) {
            console.log("[prereqs] all prerequisites satisfied");
            return;
        }
        const msg = `${missing} prerequisites missing, ${mismatched} mismatched — run /prereqs install`;
        console.log(`[prereqs] ${missing} missing, ${mismatched} mismatched — run /prereqs install`);
        if (ctx.mode === "tui") ctx.ui.notify(msg, "warning");
    });

    pi.registerCommand("prereqs", {
        description: "OMP prerequisite status, check, install, or doctor",
        getArgumentCompletions: (prefix: string) =>
            ["check", "install", "doctor"]
                .filter((s) => s.startsWith(prefix))
                .map((name) => ({ value: name, label: name })),
        handler: async (args: string, ctx) => {
            const [sub, ...rest] = args.trim().split(/\s+/).filter(Boolean);
            const itemArg = rest.join(" ");

            if (!sub || sub === "check") {
                const list = await runCheck(pi, ctx);
                if (!list) {
                    report(ctx, "prereqs check failed — see log");
                    return;
                }
                report(ctx, fmtTable(list));
                return;
            }

            if (sub === "install") {
                const list = await runCheck(pi, ctx);
                if (!list) {
                    report(ctx, "prereqs check failed — see log");
                    return;
                }
                const pending = list.results.filter(
                    (r) => r.state !== "satisfied" && r.section !== "env",
                );
                // Accept the bare item name (spec scenario: "/prereqs install
                // openspec") as well as the full section:name id.
                const todo = itemArg
                    ? pending.filter((r) => r.id === itemArg || r.name === itemArg)
                    : pending;
                if (itemArg && todo.length === 0) {
                    report(ctx, `no installable missing item '${itemArg}' (env: items are set manually)`);
                    return;
                }
                let installed = 0;
                let declinedOrFailed = 0;
                for (const item of todo) {
                    if (!itemArg) {
                        const ok = await ctx.ui.confirm(`Install ${item.id}?`, item.detail);
                        if (!ok) {
                            declinedOrFailed += 1;
                            continue;
                        }
                    }
                    // sh -c: single-quote the id; ids are manifest-derived and
                    // must never be interpreted by the shell
                    const res = await pi.exec(
                        "/bin/sh",
                        ["-lc", `${SETUP_OMP} --yes --only '${item.id.replace(/'/g, `'\\''`)}'`],
                        { cwd: ctx.cwd, timeout: 600_000 },
                    );
                    if (res.code === 0) {
                        installed += 1;
                        console.log(`[prereqs] installed ${item.id}`);
                    } else {
                        declinedOrFailed += 1;
                        console.log(`[prereqs] install failed for ${item.id}: ${(res.stderr || res.stdout).trim()}`);
                    }
                }
                const manual = list.results.filter((r) => r.section === "env" && r.state !== "satisfied");
                const parts = [`${installed} installed`, `${declinedOrFailed} declined/failed`];
                if (manual.length) parts.push(`${manual.length} env var(s) to set manually (${manual.map((m) => m.name).join(", ")})`);
                report(ctx, parts.join(", "));
                return;
            }

            if (sub === "doctor") {
                const doc = await pi.exec("omp", ["plugin", "doctor"], { timeout: 120_000 });
                const list = await runCheck(pi, ctx);
                const parts: string[] = [];
                if (doc.stdout.trim() || doc.stderr.trim()) {
                    parts.push(`omp plugin doctor:\n${(doc.stderr ? doc.stderr : doc.stdout).trim()}`);
                }
                if (list) parts.push(`prereqs:\n${fmtTable(list)}`);
                report(ctx, parts.join("\n\n") || "no output");
                return;
            }

            report(ctx, `unknown subcommand '${sub}' — usage: /prereqs [check|install [item]|doctor]`);
        },
    });
}
