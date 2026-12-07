"""Display helpers and the small amount of CSS ClassPulse uses on top of the shared theme (.streamlit/config.toml).

CSS only targets the app's own classes (cp-*) and containers created with a key (Streamlit gives them a stable
class "st-key-<key>"), never Streamlit's internal page structure. Side-by-side comparisons are plain flexbox
that wraps into one column on narrow windows. Every status is shown as text, never by colour alone.
"""
import html

CSS = """
<style>
:root { --cp-accent:#0A64D6; --cp-text:#1D1D1F; --cp-muted:#5E5E63; --cp-line:#E3E3E8; --cp-page:#F5F5F7; }
:focus-visible { outline: 2px solid var(--cp-accent) !important; outline-offset: 2px; }

/* widths: the student form reads best narrow; comparisons get more room; faculty and manage use the full width */
.st-key-student_form { max-width: 720px; margin: 0 auto; }
.st-key-student_wide { max-width: 1100px; margin: 0 auto; }

/* white cards on the grey page (containers created with key="card_...") */
[class*="st-key-card_"] { background: #FFFFFF; border-radius: 12px; }

.cp-brand { font-size: 1.25rem; font-weight: 600; color: var(--cp-text); letter-spacing: -0.01em; }
.cp-brand .cp-dot { display:inline-block; width:8px; height:8px; border-radius:50%; background:var(--cp-accent);
                    margin: 0 6px 2px 2px; }
.cp-tagline { color: var(--cp-muted); font-size: .9rem; margin-top: 2px; }

.cp-note { border-left: 3px solid var(--cp-accent); background: #FFFFFF; border-radius: 8px; padding: .6rem .9rem;
           color: var(--cp-text); font-size: .95rem; margin: .25rem 0 .75rem; }
.cp-note.cp-warn { border-left-color: #B35C00; }

.cp-pill { display:inline-block; border-radius: 999px; padding: .1rem .6rem; font-size: .85rem; font-weight: 600;
           border: 1px solid var(--cp-line); background: #FFFFFF; color: var(--cp-text); white-space: nowrap; }
.cp-pill.awaiting, .cp-pill.rerun { background:#F1F1F4; }
.cp-pill.review { background:#FFF4D6; border-color:#E8C77A; color:#5C3D00; }
.cp-pill.included { background:#E6F4EA; border-color:#A8D5B5; color:#14532D; }
.cp-pill.excluded { background:#F1F1F4; color:#5E5E63; }

.cp-compare { display:flex; flex-wrap:wrap; gap:16px; margin:.25rem 0 .5rem; }
.cp-pane { flex: 1 1 380px; min-width: 0; }
.cp-label { font-weight: 600; font-size: .95rem; color: var(--cp-text); }
.cp-sub { color: var(--cp-muted); font-size: .85rem; margin: 2px 0 6px; }

.textbox { white-space: pre-wrap; overflow-wrap: anywhere; border: 1px solid var(--cp-line); border-radius: 10px;
           padding: .75rem .9rem; font-size: .95rem; line-height: 1.55; background:#FFFFFF; color: var(--cp-text); }
.textbox.cp-original { background: var(--cp-page); border-style: dashed; }
.textbox.cp-saved { border-left: 3px solid var(--cp-accent); }
.tag { border-radius: 4px; padding: 0 .25rem; font-weight: 600; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
.tag-name  { background: rgba(10,100,214,.14); }
.tag-phone { background: rgba(30,127,59,.16); }
.tag-email { background: rgba(179,92,0,.16); }

.cp-empty { border: 1px dashed #C9C9CF; border-radius: 12px; padding: 1rem 1.1rem; background:#FFFFFF; }
.cp-empty b { display:block; margin-bottom: 2px; }
.cp-empty span { color: var(--cp-muted); font-size: .95rem; }
</style>
"""
TAG_CLASS = {"NAME": "tag-name", "PHONE": "tag-phone", "EMAIL": "tag-email"}


def html_text(s):
    # One-line HTML (newlines as <br>) so Streamlit's Markdown does not reflow
    # blank lines or auto-link e-mail addresses inside the box.
    return html.escape(s).replace("\n", "<br>")


def masked_box(masked_text: str, kind: str = "") -> str:
    """Show an already-masked text with its [NAME]/[PHONE]/[EMAIL] tags highlighted."""
    out = html_text(masked_text)
    for label, cls in TAG_CLASS.items():
        out = out.replace(f"[{label}]", f'<span class="tag {cls}">[{label}]</span>')
    return f'<div class="textbox {kind}">{out}</div>'


def plain_box(text: str, kind: str = "") -> str:
    return f'<div class="textbox {kind}">{html_text(text)}</div>'


def compare(left: tuple[str, str, str], right: tuple[str, str, str]) -> str:
    """Two panes (label, sub-label, inner HTML) side by side; they stack on narrow windows."""
    panes = "".join(f'<div class="cp-pane"><div class="cp-label">{html.escape(label)}</div>'
                    f'<div class="cp-sub">{html.escape(sub)}</div>{inner}</div>' for label, sub, inner in (left, right))
    return f'<div class="cp-compare">{panes}</div>'


def note(text: str, warn: bool = False) -> str:
    return f'<div class="cp-note{" cp-warn" if warn else ""}">{html.escape(text)}</div>'


def pill(status: str, label: str) -> str:
    return f'<span class="cp-pill {status}">{html.escape(label)}</span>'


def empty_state(title: str, text: str) -> str:
    return f'<div class="cp-empty"><b>{html.escape(title)}</b><span>{html.escape(text)}</span></div>'
