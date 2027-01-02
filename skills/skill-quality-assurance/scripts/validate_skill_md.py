from __future__ import annotations

import argparse
import ast
import json
import re
import shlex
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

VALIDATOR_VERSION = '2.2.0'
SCHEMA_VERSION = 'skill-md-validation/2'
MAX_SKILL_LINES = 500
MAX_SKILL_TOKENS = 5000
MAX_DESCRIPTION_CHARS = 1024
MAX_NAME_CHARS = 64
TOC_LINE_LIMIT = 100
TOC_HEADING_RE = re.compile(r'^#{1,3}\s+(?:Table of Contents|Contents):?\s*$', re.IGNORECASE)
HEADING_RE = re.compile(r'^(#{1,6})\s+(.*?)\s*$')
TOC_ENTRY_RE = re.compile(r'^\s*(?:[-*+]|\d+[.)])\s+\[([^\]]*)\]\(#([^)]+)\)')
TOC_PLAIN_ENTRY_RE = re.compile(r'^\s*(?:[-*+]|\d+[.)])\s+(\S.*)$')
LINK_RE = re.compile(r'\[([^\]]*)\]\(([^)]+)\)')
FENCE_OPEN_RE = re.compile(r'^ {0,3}(`{3,}|~{3,})')
FENCE_CLOSE_RE = re.compile(r'^ {0,3}(`{3,}|~{3,})\s*$')
INLINE_CODE_RE = re.compile(r'`([^`]*)`')
WINDOWS_DRIVE_RE = re.compile(r'^[A-Za-z]:[\\/]')
FILE_EXTENSIONS = ('.md', '.py', '.sh', '.js', '.ts', '.json', '.yaml', '.yml', '.txt', '.toml', '.cfg', '.ini', '.css', '.html')
SCRIPT_EXTENSIONS = ('.py', '.sh', '.bash', '.js', '.ts', '.mjs', '.cjs')
COMMAND_INTERPRETERS = {'python', 'python3', 'bash', 'sh', 'node', 'deno', 'bun'}
COMMAND_STOP_OPTIONS = {
    'python': {'-c', '-m', '-'},
    'python3': {'-c', '-m', '-'},
    'bash': {'-c'},
    'sh': {'-c'},
    'node': {'-e', '--eval'},
    'deno': {'-e'},
    'bun': {'-e'},
}
COMMAND_VALUE_OPTIONS = {'-W', '-X', '-o'}
COMMAND_NODE_VALUE_OPTIONS = {'node': {'-r', '--require'}}
GENERIC_SCRIPT_NAMES = {'script', 'utils', 'util', 'run', 'misc', 'tmp', 'temp'}
GENERIC_FUNCTION_NAMES = {'process', 'handle', 'handle_data', 'check', 'run', 'execute', 'manage', 'helper', 'do'}
XML_SIMPLE_TAG_RE = re.compile(r'</?[A-Za-z_][A-Za-z0-9:._-]*>')
XML_TAG_NAME_RE = re.compile(r'</?[A-Za-z_][A-Za-z0-9:._-]*')
RESERVED_NAMES = {'anthropic-helper', 'claude-tools'}
VAGUE_NAMES = {'helper', 'utils', 'tools', 'documents', 'data', 'files'}
TRIGGER_RE = re.compile(
    r'\b(use when|use this when|use for|whenever|if the user|if you|'
    r'when working with|when reviewing|when auditing)\b',
    re.IGNORECASE,
)
CMD_WORDS = set('python python3 py bash sh zsh node npm npx bun deno go uv pip pipx uvx make cargo pytest jq yq git gh curl wget tar unzip zip rm cp mv ls cat grep rg find xargs sed awk cut sort uniq head tail wc tee env export source set cd pwd mkdir touch chmod chown ln test echo printf read return exit true false'.split())


def _has_xml_tag(text: str) -> bool:
    start = text.find('<')
    while start != -1:
        end = text.find('>', start + 1)
        if end == -1:
            return False
        candidate = text[start:end + 1]
        if XML_SIMPLE_TAG_RE.fullmatch(candidate):
            return True
        match = XML_TAG_NAME_RE.match(candidate)
        if match and match.end() < len(candidate) - 1:
            rest = candidate[match.end():]
            if rest.startswith('>'):
                return True
            parts = rest[:-1].split()
            if parts and all('=' in part for part in parts):
                return True
        start = text.find('<', start + 1)
    return False

try:
    import yaml
    from skills_ref import validate as validate_agent_skill
except ImportError as error:
    print(json.dumps({
        'schema_version': SCHEMA_VERSION,
        'validator_version': VALIDATOR_VERSION,
        'error': f'required validator dependency is unavailable: {error}. Install the skill requirements.txt in this Python environment.',
        'exit_code': 2,
    }, indent=2))
    raise SystemExit(2)


class UniqueKeyLoader(yaml.SafeLoader):
    pass


def construct_unique_mapping(loader: yaml.SafeLoader, node: yaml.Node, deep: bool = False) -> Dict[Any, Any]:
    mapping: Dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in mapping:
            raise ValueError(f'duplicate key: {key!r}')
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, construct_unique_mapping)


def split_frontmatter(source_text: str) -> Tuple[Optional[str], str, Optional[str]]:
    text = source_text[1:] if source_text.startswith('\ufeff') else source_text
    if not text.startswith('---'):
        return None, text, 'missing YAML opening fence'
    lines = text.splitlines(keepends=True)
    if len(lines) < 3 or lines[0].strip() != '---':
        return None, text, 'malformed YAML opening fence'
    for index in range(1, len(lines)):
        if lines[index].strip() in ('---', '...'):
            raw = ''.join(lines[1:index])
            body = ''.join(lines[index + 1:])
            return raw, body, None
    return None, text, 'missing YAML closing fence'


def parse_frontmatter_mapping(raw: Optional[str]) -> Dict[Any, Any]:
    if raw is None:
        raise ValueError('no frontmatter')
    loaded = yaml.load(raw, Loader=UniqueKeyLoader)
    if loaded is None:
        return {}
    if not isinstance(loaded, dict):
        raise ValueError('frontmatter is not a mapping')
    return loaded


def canonical_anchor(value: str) -> str:
    return re.sub(r'-+', '-', value.strip())


def github_anchor(value: str) -> str:
    slug = value.strip().lower()
    slug = slug.replace('—', '-').replace('–', '-').replace('’', "'")
    slug = re.sub(r'[^\w\s-]', '', slug, flags=re.UNICODE)
    slug = re.sub(r'\s+', '-', slug.strip())
    return slug.strip('-')


def map_headings_to_slugs(headings: Iterable[str]) -> List[str]:
    slugs: List[str] = []
    counts: Dict[str, int] = {}
    for heading in headings:
        base = github_anchor(heading)
        count = counts.get(base, 0)
        slugs.append(base if count == 0 else f'{base}-{count + 1}')
        counts[base] = count + 1
    return slugs


def count_token_estimate(text: str) -> Tuple[int, str]:
    words = len(re.findall(r'\S+', text))
    return int(words * 1.35 + 0.5), 'whitespace-estimate v1 (words*1.35)'


class Findings:
    def __init__(self) -> None:
        self.items: List[Dict[str, Any]] = []

    def add(self, rule_id: str, severity: str, status: str, location: str, evidence: str, rationale: str, remediation: str = '', verification: str = '', applicable: bool = True, reference_targets: Optional[List[str]] = None) -> None:
        item = {'rule': rule_id, 'severity': severity, 'status': status, 'location': location, 'evidence': evidence, 'rationale': rationale, 'remediation': remediation, 'verification': verification, 'applicable': applicable}
        if reference_targets is not None:
            item['reference_targets'] = list(dict.fromkeys(reference_targets))
        self.items.append(item)

    def by_rule(self, rule_id: str) -> List[Dict[str, Any]]:
        return [item for item in self.items if item['rule'] == rule_id]


def validate_frontmatter(frontmatter: Optional[Dict[Any, Any]], parse_error: Optional[str], skill_root: Path, findings: Findings) -> None:
    location = (skill_root / 'SKILL.md').relative_to(skill_root).as_posix()
    if parse_error is not None or frontmatter is None:
        findings.add('S01', 'BLOCKER', 'fail', location, f'frontmatter_error={parse_error or "missing"}', 'A portable skill requires one valid YAML frontmatter document.', 'Correct the frontmatter; keep one document with unique keys.', 'Re-run; expect S01 pass.')
        return
    blockers: List[str] = []
    minors: List[str] = []
    name = frontmatter.get('name')
    description = frontmatter.get('description')
    if not isinstance(name, str) or not name:
        blockers.append('name must be a non-empty string')
    else:
        if _has_xml_tag(name):
            blockers.append('name_xml_tag=true')
        if name.lower() in RESERVED_NAMES:
            blockers.append(f'reserved_name={name}')
        elif name.lower() in VAGUE_NAMES:
            minors.append(f'vague_name={name}')
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', name) or len(name) > MAX_NAME_CHARS:
            blockers.append('name must be lowercase kebab-case with 1-64 characters')
        elif name != skill_root.name:
            blockers.append(f'name {name!r} does not match directory {skill_root.name!r}')
    if not isinstance(description, str) or not description.strip():
        blockers.append('description must be a non-empty string')
    else:
        if _has_xml_tag(description):
            blockers.append('description_xml_tag=true')
        if len(description) > MAX_DESCRIPTION_CHARS:
            blockers.append(f'description exceeds {MAX_DESCRIPTION_CHARS} characters')
        if not TRIGGER_RE.search(description):
            minors.append('description_trigger=false')
    if not blockers:
        blockers.extend(f'skills-ref: {error}' for error in validate_agent_skill(skill_root))
    if blockers:
        findings.add('S01', 'BLOCKER', 'fail', location, '; '.join(blockers), 'Portable frontmatter must satisfy Agent Skills and the local naming and description rules.', 'Correct the frontmatter and re-run S01.', 'Re-run; expect S01 pass.')
    if minors:
        findings.add('S01', 'MINOR', 'fail', location, '; '.join(minors), 'Name and description should use specific, non-generic language and a use-when trigger.', 'Use a descriptive non-vague name and include a trigger such as Use when..., then re-run.', 'Re-run; expect S01 pass.')
    if not blockers and not minors:
        findings.add('S01', 'BLOCKER', 'pass', location, f'name={name!r} description_chars={len(description)}', 'Frontmatter passed skills-ref and the local naming and description rules.', '', 'Re-run; expect S01 pass.')


def validate_guidance_limits(skill_root: Path, findings: Findings) -> None:
    path = skill_root / 'SKILL.md'
    text = path.read_text(encoding='utf-8')
    lines = text.splitlines()
    tokens, estimator = count_token_estimate(text)
    if len(lines) > MAX_SKILL_LINES:
        severity, status = 'BLOCKER', 'fail'
        evidence = f'physical_lines={len(lines)} limit={MAX_SKILL_LINES} estimated_tokens={tokens} estimator={estimator}'
    elif tokens > MAX_SKILL_TOKENS:
        severity, status = 'MAJOR', 'fail'
        evidence = f'estimated_tokens={tokens} limit={MAX_SKILL_TOKENS} estimator={estimator} physical_lines={len(lines)}'
    else:
        severity, status = 'BLOCKER', 'pass'
        evidence = f'physical_lines={len(lines)} limit={MAX_SKILL_LINES} estimated_tokens={tokens} limit={MAX_SKILL_TOKENS} estimator={estimator}'
    findings.add('S02', severity, status, 'SKILL.md', evidence, 'The skill keeps a bounded loader and a focused body; token counts are estimates.', 'Move stable detail into references or shorten the file, then re-run.', 'Re-run; expect S02 pass.')


def extract_table_of_contents(lines: Sequence[str]) -> Tuple[Optional[int], List[str]]:
    start: Optional[int] = None
    for index, line in enumerate(lines[:TOC_LINE_LIMIT]):
        if TOC_HEADING_RE.match(line):
            start = index
            break
    if start is None:
        return None, []
    entries: List[str] = []
    plain_counts: Dict[str, int] = {}
    index = start + 1
    if index < len(lines) and not lines[index].strip():
        index += 1
    while index < len(lines):
        line = lines[index]
        if line.startswith('#') or not line.strip():
            break
        match = TOC_ENTRY_RE.match(line)
        if match:
            entries.append(match.group(2).strip())
            index += 1
            continue
        plain = TOC_PLAIN_ENTRY_RE.match(line)
        if plain:
            base = github_anchor(plain.group(1))
            count = plain_counts.get(base, 0)
            entries.append(base if count == 0 else f'{base}-{count + 1}')
            plain_counts[base] = count + 1
            index += 1
            continue
        break
    return start + 1, entries


def validate_table_of_contents(markdown_path: Path, skill_root: Path, findings: Findings) -> None:
    text = markdown_path.read_text(encoding='utf-8')
    lines = text.splitlines()
    location = markdown_path.relative_to(skill_root).as_posix()
    if len(lines) <= TOC_LINE_LIMIT:
        findings.add('S03', 'BLOCKER', 'not_applicable', location, f'lines={len(lines)} threshold={TOC_LINE_LIMIT}', 'A TOC is required only for markdown files longer than 100 lines.', 'No action.', 'Re-run; expect S03 not_applicable.')
        return
    start, entries = extract_table_of_contents(lines)
    if start is None or start > TOC_LINE_LIMIT:
        findings.add('S03', 'BLOCKER', 'fail', location, f'lines={len(lines)} toc_start={start} threshold={TOC_LINE_LIMIT}', 'A markdown file over 100 lines needs a TOC within the first 100 lines.', 'Add a TOC within the first 100 lines.', 'Re-run; expect S03 pass.')
        return
    parsed_headings = []
    for index, line in enumerate(lines):
        match = HEADING_RE.match(line)
        if match:
            parsed_headings.append((index, match.group(2), match.group(1)))
    headings = [heading for _index, heading, _level in parsed_headings]
    heading_slugs = map_headings_to_slugs(headings)
    heading_canonical = {canonical_anchor(slug) for slug in heading_slugs}
    missing_entries = [entry for entry in entries if canonical_anchor(entry) not in heading_canonical]
    toc_line_indexes = {
        index
        for index, line in enumerate(lines[:TOC_LINE_LIMIT])
        if TOC_HEADING_RE.match(line)
    }
    h2_pairs = [
        (heading, slug)
        for (line_index, heading, level), slug in zip(parsed_headings, heading_slugs)
        if level == '##' and line_index not in toc_line_indexes
    ]
    toc_canonical = {canonical_anchor(entry) for entry in entries}
    missing_h2 = sorted(slug for _heading, slug in h2_pairs if canonical_anchor(slug) not in toc_canonical)
    if missing_entries or missing_h2:
        findings.add('S03', 'BLOCKER', 'fail', location, f'lines={len(lines)} toc_start={start} entries={len(entries)} missing_entries={missing_entries[:8]} missing_h2={missing_h2[:8]}', 'A long markdown file needs a complete, resolvable TOC covering every H2 heading, including duplicate headings distinctly.', 'Add the missing entries or correct the anchors and re-run.', 'Re-run; expect S03 pass.')
    else:
        findings.add('S03', 'BLOCKER', 'pass', location, f'lines={len(lines)} toc_start={start} entries={len(entries)} h2={len(h2_pairs)}', 'The TOC is within the first 100 lines and covers every H2 heading with resolvable anchors.', '', 'Re-run; expect S03 pass.')


def looks_like_path(token: str) -> bool:
    value = token.strip()
    if not value or any(char in value for char in '<>|*?[]$') or any(char in value for char in '\n\t') or ' ' in value:
        return False
    if value.startswith('-') or value.startswith(('http://', 'https://', 'mailto:', '#')) or is_windows_path(value):
        return False
    if value.split('/')[0] in CMD_WORDS:
        return False
    return '/' in value or value.endswith(FILE_EXTENSIONS)


def looks_like_file_reference(token: str) -> bool:
    if not looks_like_path(token):
        return False
    final = token.rstrip('/').rsplit('/', 1)[-1]
    return bool(final) and not final.isdigit()


def is_windows_path(value: str) -> bool:
    if '\\' not in value:
        return False
    if WINDOWS_DRIVE_RE.match(value):
        return True
    return bool(re.search(r'\.(?:md|py|sh|js|ts|json|yaml|yml|txt|toml|cfg|ini|css|html)$', value))


def iter_fenced_blocks(text: str) -> Iterable[str]:
    fence: Optional[str] = None
    buffer: List[str] = []
    for line in text.splitlines():
        if fence is None:
            opening = FENCE_OPEN_RE.match(line)
            if opening:
                fence = opening.group(1)
                buffer = []
                continue
        else:
            closing = FENCE_CLOSE_RE.match(line)
            if closing and closing.group(1)[0] == fence[0] and len(closing.group(1)) >= len(fence):
                yield '\n'.join(buffer)
                fence = None
                buffer = []
                continue
            buffer.append(line)


def command_targets(text: str) -> Iterable[str]:
    for block in iter_fenced_blocks(text):
        for line in block.splitlines():
            try:
                tokens = shlex.split(line, comments=False, posix=True)
            except ValueError:
                continue
            if not tokens or tokens[0] not in COMMAND_INTERPRETERS:
                continue
            stop_options = COMMAND_STOP_OPTIONS.get(tokens[0], set())
            value_options = COMMAND_VALUE_OPTIONS | COMMAND_NODE_VALUE_OPTIONS.get(tokens[0], set())
            index = 1
            while index < len(tokens):
                token = tokens[index]
                if token == '--':
                    index += 1
                    continue
                if token == '-' or token.startswith('-'):
                    if token in stop_options:
                        index += 2
                        break
                    if token in value_options:
                        index += 2
                        continue
                    index += 1
                    continue
                if token.endswith(SCRIPT_EXTENSIONS):
                    yield token
                    break
                index += 1


def validate_references(markdown_path: Path, skill_root: Path, findings: Findings) -> None:
    text = markdown_path.read_text(encoding='utf-8')
    base = markdown_path.parent
    root = skill_root.resolve()
    blockers: List[str] = []
    majors: List[str] = []
    checked = 0

    def resolve_reference(target: str) -> None:
        nonlocal checked
        cleaned = target.strip()
        if not cleaned or cleaned.startswith('#'):
            return
        if is_windows_path(cleaned):
            blockers.append(target)
            return
        if ' ' in cleaned:
            cleaned = cleaned.split()[0]
        cleaned = cleaned.split('#', 1)[0]
        if not cleaned:
            return
        checked += 1
        if cleaned.startswith('/') or cleaned.startswith('~') or re.match(r'^[A-Za-z]:', cleaned):
            blockers.append(target)
            return
        candidate = (base / cleaned).resolve()
        try:
            candidate.relative_to(root)
        except ValueError:
            blockers.append(target)
            return
        if candidate.is_dir() or candidate.exists():
            return
        majors.append(target)

    for match in LINK_RE.finditer(text):
        target = match.group(2)
        if target.strip().startswith(('http://', 'https://', 'mailto:')):
            continue
        resolve_reference(target)
    for match in INLINE_CODE_RE.finditer(text):
        token = match.group(1).strip()
        line_start = text.rfind('\n', 0, match.start()) + 1
        line_end = text.find('\n', match.start())
        line_text = text[line_start: line_end if line_end != -1 else len(text)]
        if line_text.lstrip().startswith(('- Boundaries:', '- Example:')):
            continue
        fragment_free = token.split('#', 1)[0]
        if is_windows_path(fragment_free) and fragment_free.endswith(FILE_EXTENSIONS):
            resolve_reference(token)
        elif looks_like_file_reference(fragment_free):
            resolve_reference(token)
    for target in command_targets(text):
        cleaned = target.split('#', 1)[0]
        if not cleaned:
            continue
        if is_windows_path(cleaned):
            blockers.append(target)
            continue
        if cleaned.startswith('/') or cleaned.startswith('~') or re.match(r'^[A-Za-z]:', cleaned):
            majors.append(target)
            continue
        checked += 1
        candidate = (root / cleaned).resolve()
        try:
            candidate.relative_to(root)
        except ValueError:
            blockers.append(target)
            continue
        if candidate.is_dir() or candidate.exists():
            continue
        majors.append(target)

    location = markdown_path.relative_to(skill_root).as_posix()
    if blockers:
        findings.add('S04', 'BLOCKER', 'fail', location, f'checked={checked} blockers={blockers[:8]}', 'References must stay package-relative and resolvable; escapes, absolute/home paths, and Windows paths are not portable.', 'Use package-relative links, remove machine-specific paths, and re-run.', 'Re-run; expect S04 pass.', reference_targets=blockers)
    if majors:
        findings.add('S04', 'MAJOR', 'fail', location, f'checked={checked} unresolved={majors[:8]}', 'Required relative references and documented commands must resolve within the skill package.', 'Create the referenced file or correct the path, then re-run.', 'Re-run; expect S04 pass.', reference_targets=majors)
    if not blockers and not majors:
        findings.add('S04', 'BLOCKER', 'pass', location, f'checked={checked}', 'References and documented command paths are package-relative and resolvable.', '', 'Re-run; expect S04 pass.')


def normalize_link_target(target: str) -> str:
    cleaned = target.strip()
    if cleaned.startswith('<') and cleaned.endswith('>'):
        cleaned = cleaned[1:-1]
    cleaned = cleaned.split('#', 1)[0].split('?', 1)[0]
    if cleaned.startswith('./'):
        cleaned = cleaned[2:]
    return cleaned


def markdown_files(skill_root: Path) -> List[Path]:
    files = [skill_root / 'SKILL.md']
    references = skill_root / 'references'
    if references.is_dir():
        files.extend(sorted(path for path in references.rglob('*.md') if path.is_file()))
    return [path for path in files if path.is_file()]


def script_files(skill_root: Path) -> List[Path]:
    scripts = skill_root / 'scripts'
    if not scripts.is_dir():
        return []
    return sorted(path for path in scripts.rglob('*') if path.is_file() and path.suffix in SCRIPT_EXTENSIONS)


def all_markdown_text(skill_root: Path) -> str:
    return '\n'.join(path.read_text(encoding='utf-8') for path in markdown_files(skill_root) if path.is_file())


def audit_scripts(skill_root: Path, findings: Findings, skip_scripts: bool) -> None:
    if skip_scripts:
        findings.add('S06', 'BLOCKER', 'not_applicable', 'scripts', 'skip_scripts=true', 'Script audits are disabled by --skip-scripts.', 'Remove the flag or run the audit.', 'Re-run; expect S06 not_applicable.')
        findings.add('S07', 'BLOCKER', 'not_applicable', 'scripts', 'skip_scripts=true', 'Script/command integrity is disabled by --skip-scripts.', 'Remove the flag or run the audit.', 'Re-run; expect S07 not_applicable.')
        return
    files = script_files(skill_root)
    if not files:
        findings.add('S06', 'BLOCKER', 'not_applicable', 'scripts', 'scripts_dir_missing', 'Script auditing requires a scripts directory.', 'No action; omit scripts or add them under scripts/.', 'Re-run; expect S06 not_applicable.')
        findings.add('S07', 'BLOCKER', 'not_applicable', 'scripts', 'scripts_dir_missing', 'Script/command integrity requires a scripts directory.', 'No action; omit scripts or add them under scripts/.', 'Re-run; expect S07 not_applicable.')
        return
    s06_fail = False
    s07_fail = False
    for path in files:
        relative = path.relative_to(skill_root).as_posix()
        if path.stem in GENERIC_SCRIPT_NAMES:
            s06_fail = True
            findings.add('S06', 'MAJOR', 'fail', relative, f'generic_file_name={path.stem}', 'Script file names should describe the specific action or domain, not a generic name.', 'Rename the script to a descriptive action/domain name in a dedicated commit.', 'Re-run; expect S06 pass.')
        if path.suffix == '.py':
            try:
                tree = ast.parse(path.read_text(encoding='utf-8'))
            except (SyntaxError, OSError):
                s06_fail = True
                findings.add('S06', 'ADVISORY', 'fail', relative, 'script_parse_error=true', 'The script could not be parsed for function-name checking.', 'Fix the syntax or exclude the file with a documented reason.', 'Re-run; expect S06 pass.')
                continue
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in GENERIC_FUNCTION_NAMES:
                    s06_fail = True
                    findings.add('S06', 'MAJOR', 'fail', f'{relative}:{node.name}', f'generic_function_name={node.name}', 'Function names should use verb_noun or action_target, not a generic verb alone.', 'Rename the function to a descriptive action/object name in a dedicated commit.', 'Re-run; expect S06 pass.')
        elif path.suffix in ('.sh', '.bash'):
            text = path.read_text(encoding='utf-8')
            for match in re.finditer(r'^\s*function\s+([A-Za-z0-9_]+)|^\s*([A-Za-z0-9_]+)\s*\(\)\s*\{', text, re.MULTILINE):
                name = match.group(1) or match.group(2)
                if name in GENERIC_FUNCTION_NAMES:
                    s06_fail = True
                    findings.add('S06', 'MAJOR', 'fail', f'{relative}:{name}', f'generic_function_name={name}', 'Shell function names should use verb_noun or action_target, not a generic verb alone.', 'Rename the function to a descriptive action/object name in a dedicated commit.', 'Re-run; expect S06 pass.')
    referenced = all_markdown_text(skill_root)
    for path in files:
        relative = path.relative_to(skill_root).as_posix()
        if relative not in referenced and path.stem not in referenced:
            s07_fail = True
            findings.add('S07', 'ADVISORY', 'fail', relative, 'unreferenced_script=true', 'Every script should be linked from SKILL.md or a reference, or documented as an intentional internal helper.', 'Link the script from SKILL.md or add an internal-helper note, then re-run.', 'Re-run; expect S07 pass.')
    text = all_markdown_text(skill_root)
    for target in command_targets(text):
        cleaned = target.split('#', 1)[0]
        if cleaned.startswith('/') or cleaned.startswith('~') or re.match(r'^[A-Za-z]:', cleaned):
            s07_fail = True
            findings.add('S07', 'MAJOR', 'fail', f'command:{target}', f'non_portable_command_path={target}', 'Documented commands should use portable package-relative paths, not absolute/home paths.', 'Use a package-relative command or document the external tool and its install path.', 'Re-run; expect S07 pass.')
    if not s06_fail:
        findings.add('S06', 'BLOCKER', 'pass', 'scripts', f'script_count={len(files)}', 'Script file and function names follow the documented naming standards.', '', 'Re-run; expect S06 pass.')
    if not s07_fail:
        findings.add('S07', 'BLOCKER', 'pass', 'scripts', f'script_count={len(files)}', 'Scripts are referenced or intentionally internal, and documented commands use portable paths.', '', 'Re-run; expect S07 pass.')


def audit_reference_depth(skill_root: Path, findings: Findings) -> None:
    references = skill_root / 'references'
    if not references.is_dir():
        findings.add('S08', 'BLOCKER', 'not_applicable', 'references', 'references_dir_missing', 'Reference depth checks require a references directory.', 'No action; omit references or add them under references/.', 'Re-run; expect S08 not_applicable.')
        return
    skill_text = (skill_root / 'SKILL.md').read_text(encoding='utf-8')
    linked_paths = {normalize_link_target(match.group(2)) for match in LINK_RE.finditer(skill_text)}
    linked_paths.update(normalize_link_target(match.group(1)) for match in INLINE_CODE_RE.finditer(skill_text))
    s08_fail = False
    reference_count = 0
    for path in sorted(references.rglob('*.md')):
        reference_count += 1
        relative = path.relative_to(skill_root).as_posix()
        depth = len(path.relative_to(references).parts)
        if depth > 1:
            s08_fail = True
            findings.add('S08', 'MAJOR', 'fail', relative, f'reference_depth={depth} path={relative}', 'References must stay one level deep under references/.', 'Move the file to references/ or link it from SKILL.md at one level.', 'Re-run; expect S08 pass.')
        elif depth == 1:
            if relative not in linked_paths and normalize_link_target(relative) not in linked_paths:
                s08_fail = True
                findings.add('S08', 'ADVISORY', 'fail', relative, 'unlinked_reference=true', 'Every depth-1 reference should be linked from SKILL.md for progressive disclosure.', 'Add a link from SKILL.md or document why it is not loaded automatically.', 'Re-run; expect S08 pass.')
    for path in sorted(references.rglob('*.md')):
        text = path.read_text(encoding='utf-8')
        for match in LINK_RE.finditer(text):
            target = match.group(2).split('#', 1)[0]
            if not target or target.startswith(('http://', 'https://', 'mailto:', '#')):
                continue
            candidate = (path.parent / target).resolve()
            try:
                candidate.relative_to(skill_root.resolve())
            except ValueError:
                continue
            if candidate.is_file() and candidate.suffix == '.md' and candidate != path.resolve():
                s08_fail = True
                findings.add('S08', 'MAJOR', 'fail', path.relative_to(skill_root).as_posix(), f'cross_reference_link={candidate.relative_to(skill_root).as_posix()}', 'References should not link to other reference files.', 'Move the target to one level or replace the link with a pointer in SKILL.md.', 'Re-run; expect S08 pass.')
    if not s08_fail:
        findings.add('S08', 'BLOCKER', 'pass', 'references', f'reference_count={reference_count}', 'References are one level deep, linked from SKILL.md, and not cross-linked.', '', 'Re-run; expect S08 pass.')


def load_evals(path: Path) -> Dict[str, Any]:
    text = path.read_text(encoding='utf-8')
    if path.suffix.lower() == '.json':
        data = json.loads(text)
    else:
        data = yaml.load(text, Loader=yaml.SafeLoader)
    if not isinstance(data, dict) or not isinstance(data.get('cases'), list):
        raise ValueError('evals file must be a mapping with a cases list')
    return data


def resolve_evals_path(evals: Optional[Path], root: Path) -> Optional[Path]:
    if evals is None:
        return None
    candidate = (evals if evals.is_absolute() else root / evals).resolve()
    allowed = {root / 'evals.yaml', root / 'evals.yml', root / 'evals.json'}
    if candidate in allowed:
        return candidate
    raise ValueError('evals file must be evals.yaml, evals.yml, or evals.json directly inside the skill root')


VENDOR_MODEL_PATTERN = re.compile(r"(?:claude|haiku|sonnet|opus)", re.IGNORECASE)


def model_identifiers(models: Any) -> List[str]:
    if not isinstance(models, list):
        raise ValueError('models must be a list of model identifiers')
    identifiers: List[str] = []
    for model in models:
        if not isinstance(model, str) or not model.strip():
            raise ValueError('models must contain non-empty model identifiers')
        identifiers.append(model.strip())
    return identifiers


def audit_evals(findings: Findings, evals_path: Optional[Path]) -> None:
    if evals_path is None:
        findings.add('S09', 'BLOCKER', 'not_applicable', 'evals', 'evals_not_supplied', 'Evaluation coverage is optional; supply an eval file to check case count and model metadata.', 'Run with --evals <path> or omit the optional check.', 'Re-run; expect S09 not_applicable.')
        return
    data = load_evals(evals_path)
    cases = data['cases']
    s09_fail = False
    if len(cases) < 3:
        s09_fail = True
        findings.add('S09', 'MAJOR', 'fail', 'evals', f'evaluation_cases={len(cases)} limit=3', 'The skill should include at least three evaluation cases.', 'Add representative cases, then re-run with --evals.', 'Re-run; expect S09 pass.')
    models = data.get('models')
    if models is None:
        s09_fail = True
        findings.add('S09', 'ADVISORY', 'fail', 'evals', 'model_coverage_not_recorded', 'Model coverage was not recorded in the eval file.', 'Add a models list when recording evaluations.', 'Re-run; expect S09 pass.')
    else:
        identifiers = model_identifiers(models)
        distinct_models = len(set(identifiers))
        vendor_models = [identifier for identifier in identifiers if VENDOR_MODEL_PATTERN.search(identifier)]
        if vendor_models:
            s09_fail = True
            findings.add('S09', 'MAJOR', 'fail', 'evals', 'vendor_model_names=' + ','.join(vendor_models), 'The eval model list must use provider-neutral identifiers and must not name a specific vendor model tier (for example, claude/haiku/sonnet/opus).', 'Replace vendor-specific names with provider-neutral labels such as model-a/model-b/model-c, then re-run.', 'Re-run; expect S09 pass.')
        if distinct_models < 3:
            s09_fail = True
            findings.add('S09', 'MAJOR', 'fail', 'evals', f'model_coverage={distinct_models} limit=3', 'The planned model matrix should include at least three distinct models.', 'Record the models you plan to test, then re-run.', 'Re-run; expect S09 pass.')
        if not s09_fail:
            findings.add('S09', 'BLOCKER', 'pass', 'evals', f'cases={len(cases)} models={distinct_models}', 'The eval file includes at least three cases and three distinct provider-neutral recorded models.', '', 'Re-run; expect S09 pass.')


def build_fixture(lines: int, with_toc: bool = True, extra_heading: Optional[str] = None, toc_extra: Optional[str] = None, toc_style: str = 'link', toc_body: Optional[str] = None) -> str:
    frontmatter = "---\nname: fixture-skill\ndescription: Use when fixture boundary testing.\nlicense: MIT\n---\n"
    if toc_style == 'plain':
        toc = '## Table of Contents\n\n- Body\n' if with_toc else ''
        if toc_extra:
            toc += toc_extra
    else:
        toc = '## Table of Contents\n\n- [Body](#body)\n' if with_toc else ''
        if toc_extra:
            toc = toc.replace('- [Body](#body)\n', '- [Body](#body)\n' + toc_extra)
    heading = '## Body\n\n'
    if extra_heading:
        heading += extra_heading + '\n\n'
    head_lines = frontmatter.splitlines() + toc.splitlines() + (toc_body or '').splitlines() + heading.splitlines()
    padding_needed = lines - len(head_lines)
    if padding_needed < 0:
        raise ValueError('fixture too small')
    return ''.join(line + '\n' for line in head_lines) + ''.join(f'p{index}\n' for index in range(padding_needed))


def run_boundary_self_tests() -> List[Dict[str, Any]]:
    cases: List[Dict[str, Any]] = []

    def check_fixture(name: str, text: str, expected_rule: str, expected_status: str, extra_files: Optional[Dict[str, str]] = None, root_name: str = 'fixture-skill', evals: Optional[str] = None, skip_scripts: bool = False) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / root_name
            root.mkdir()
            (root / 'SKILL.md').write_text(text, encoding='utf-8')
            for relative, content in (extra_files or {}).items():
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding='utf-8')
            eval_path = None
            if evals is not None:
                eval_path = root / 'evals.yaml'
                eval_path.write_text(evals, encoding='utf-8')
            report = evaluate_skill(root, evals=eval_path, skip_scripts=skip_scripts)
            statuses = [result['status'] for result in report['results'] if result['rule'] == expected_rule]
            if not statuses:
                actual = 'missing'
            elif expected_status == 'pass':
                actual = 'pass' if all(status == 'pass' for status in statuses) else 'fail'
            elif expected_status == 'fail':
                actual = 'fail' if any(status == 'fail' for status in statuses) else 'pass'
            else:
                actual = 'not_applicable' if all(status == 'not_applicable' for status in statuses) else 'fail'
            cases.append({'case': name, 'rule': expected_rule, 'expected': expected_status, 'actual': actual, 'pass': actual == expected_status})

    check_fixture('good-short', build_fixture(80, with_toc=False), 'S01', 'pass')
    check_fixture('toc-100-lines', build_fixture(100, with_toc=True), 'S03', 'not_applicable')
    check_fixture('toc-101-lines', build_fixture(101, with_toc=True), 'S03', 'pass')
    check_fixture('lines-499', build_fixture(499, with_toc=True), 'S02', 'pass')
    check_fixture('lines-500', build_fixture(500, with_toc=True), 'S02', 'pass')
    check_fixture('lines-501', build_fixture(501, with_toc=True), 'S02', 'fail')
    check_fixture('duplicate-key', '---\nname: fixture-skill\nname: fixture-skill\ndescription: Duplicate key fixture.\n---\n\nBody.\n', 'S01', 'fail')
    check_fixture('name-mismatch', '---\nname: wrong-name\ndescription: Name mismatch fixture.\nlicense: MIT\n---\n\nBody.\n', 'S01', 'fail')
    check_fixture('broken-ref', '---\nname: fixture-skill\ndescription: Broken reference fixture.\nlicense: MIT\n---\n\nSee `references/missing.md`.\n', 'S04', 'fail')
    check_fixture('escape-ref', '---\nname: fixture-skill\ndescription: Escaping reference fixture.\nlicense: MIT\n---\n\nSee `../../etc/passwd`.\n', 'S04', 'fail')
    check_fixture('absolute-ref', '---\nname: fixture-skill\ndescription: Absolute reference fixture.\nlicense: MIT\n---\n\nSee `/etc/passwd`.\n', 'S04', 'fail')
    check_fixture('toc-missing-entry', build_fixture(101, with_toc=True, extra_heading='## More'), 'S03', 'fail')
    check_fixture('toc-unresolved', build_fixture(101, with_toc=True, toc_extra='- [Missing](#missing)\n'), 'S03', 'fail')
    check_fixture('plain-toc-pass', build_fixture(101, with_toc=True, toc_style='plain'), 'S03', 'pass')
    check_fixture('toc-content-bullets', build_fixture(101, with_toc=True, toc_body='\n- content bullet one\n- content bullet two\n'), 'S03', 'pass')
    check_fixture('xml-description', '---\nname: fixture-skill\ndescription: Use when <extract> text.\n---\n\nBody.\n', 'S01', 'fail')
    check_fixture(
        'xml-description-with-attributes',
        '---\nname: fixture-skill\n'
        'description: Use when <extract sensitive="true" type="text"> text.\n'
        '---\n\nBody.\n',
        'S01',
        'fail',
    )
    check_fixture('reserved-name', '---\nname: claude-tools\ndescription: Use when reserved name fixture.\n---\n\nBody.\n', 'S01', 'fail', root_name='claude-tools')
    check_fixture('vague-name', '---\nname: utils\ndescription: Use when vague name fixture.\n---\n\nBody.\n', 'S01', 'fail', root_name='utils')
    check_fixture('missing-trigger', '---\nname: fixture-skill\ndescription: Checks boundary fixtures.\n---\n\nBody.\n', 'S01', 'fail')
    check_fixture('duplicate-h2-missing-entry', build_fixture(101, with_toc=True, extra_heading='## Setup').replace('## Setup\n\n', '## Setup\n\nfirst\n\n## Setup\n\nsecond\n', 1), 'S03', 'fail')
    check_fixture('windows-path', '---\nname: fixture-skill\ndescription: Use when windows path fixture.\nlicense: MIT\n---\n\nSee [guide](scripts\\guide.md).\n', 'S04', 'fail', extra_files={'scripts/guide.md': 'Fixture guide.\n'})
    check_fixture('fenced-missing-command', '---\nname: fixture-skill\ndescription: Use when fenced command fixture.\nlicense: MIT\n---\n\n```bash\npython scripts/missing.py\n```\n', 'S04', 'fail')
    check_fixture(
        'parent-reference-valid',
        '---\nname: fixture-skill\ndescription: Use when parent reference fixture.\nlicense: MIT\n---\n\nBody.\n',
        'S04',
        'pass',
        extra_files={
            'references/notes.md': 'See `../scripts/tool.py`.\n',
            'scripts/tool.py': 'def main():\n    return 0\n',
        },
    )
    check_fixture(
        'parent-escape-invalid',
        '---\nname: fixture-skill\ndescription: Use when parent escape fixture.\nlicense: MIT\n---\n\nBody.\n',
        'S04',
        'fail',
        extra_files={'references/notes.md': 'See `../../etc/passwd`.\n'},
    )
    check_fixture('generic-script', '---\nname: fixture-skill\ndescription: Use when generic script fixture.\nlicense: MIT\n---\n\nBody.\n', 'S06', 'fail', extra_files={'scripts/utils.py': 'def main():\n    return 0\n'})
    check_fixture('generic-function', '---\nname: fixture-skill\ndescription: Use when generic function fixture.\nlicense: MIT\n---\n\nBody.\n', 'S06', 'fail', extra_files={'scripts/validate_fixture.py': 'def process(data):\n    return data\n'})
    check_fixture('nested-reference', '---\nname: fixture-skill\ndescription: Use when nested reference fixture.\nlicense: MIT\n---\n\nBody.\n', 'S08', 'fail', extra_files={'references/sub/deep.md': 'Deep reference.\n'})
    check_fixture('unlinked-reference', '---\nname: fixture-skill\ndescription: Use when unlinked reference fixture.\nlicense: MIT\n---\n\nBody.\n', 'S08', 'fail', extra_files={'references/unlinked.md': 'Unlinked reference.\n'})
    check_fixture('two-evals', '---\nname: fixture-skill\ndescription: Use when two eval fixture.\nlicense: MIT\n---\n\nBody.\n', 'S09', 'fail', evals='cases:\n  - id: C1\n    expected: one\n  - id: C2\n    expected: two\n')
    check_fixture('skip-scripts', '---\nname: fixture-skill\ndescription: Use when skip scripts fixture.\nlicense: MIT\n---\n\nBody.\n', 'S06', 'not_applicable', extra_files={'scripts/utils.py': 'def main():\n    return 0\n'}, skip_scripts=True)
    return cases


def add_self_test_result(findings: Findings, cases: List[Dict[str, Any]]) -> None:
    failed = [case for case in cases if not case['pass']]
    findings.add('S05', 'BLOCKER', 'fail' if failed else 'pass', 'self-test', f'cases={len(cases)} failed={len(failed)} details={failed[:6]}', 'Boundary fixtures prove the structural rules and the self-test contract.', 'Fix the failing fixture or rule implementation, then re-run --self-test.', 'Re-run; expect S05 pass.')
    findings.items[-1]['cases'] = cases


def summarize_results(results: List[Dict[str, Any]]) -> Dict[str, int]:
    summary = {'total': len(results), 'pass': 0, 'fail': 0, 'error': 0, 'warn': 0, 'not_applicable': 0, 'blockers': 0, 'majors': 0, 'minors': 0, 'advisories': 0}
    for result in results:
        status = result['status']
        summary[status] = summary.get(status, 0) + 1
        if status == 'fail':
            if result['severity'] == 'BLOCKER':
                summary['blockers'] += 1
            elif result['severity'] == 'MAJOR':
                summary['majors'] += 1
            elif result['severity'] == 'MINOR':
                summary['minors'] += 1
            elif result['severity'] == 'ADVISORY':
                summary['advisories'] += 1
    return summary


def determine_exit_code(results: List[Dict[str, Any]], fail_on: str = 'any', strict_major: bool = False) -> int:
    if any(result['status'] == 'error' for result in results):
        return 2
    failures = [result for result in results if result['status'] == 'fail']
    if not failures:
        return 0
    if any(result['severity'] == 'BLOCKER' for result in failures):
        if fail_on == 'none':
            return 0
        return 1
    if fail_on == 'none':
        return 0
    if fail_on == 'blocker':
        return 0
    if strict_major and any(result['severity'] == 'MAJOR' for result in failures):
        return 1
    if fail_on == 'major':
        return 1 if any(result['severity'] == 'MAJOR' for result in failures) else 3
    if fail_on == 'minor':
        return 1 if any(result['severity'] in ('MAJOR', 'MINOR') for result in failures) else 3
    if fail_on == 'advisory':
        return 3 if any(result['severity'] == 'ADVISORY' for result in failures) else 1
    return 3


def _report(skill_root: Path, results: List[Dict[str, Any]], include_root: bool, fail_on: str, strict_major: bool) -> Dict[str, Any]:
    exit_code = determine_exit_code(results, fail_on, strict_major)
    report = {'schema_version': SCHEMA_VERSION, 'validator_version': VALIDATOR_VERSION, 'root_name': skill_root.name, 'results': results, 'summary': summarize_results(results), 'ok': exit_code == 0, 'exit_code': exit_code}
    if include_root:
        report['root'] = str(skill_root)
    return report


def validate_symlink_safety(markdown_path: Path, skill_root: Path, findings: Findings) -> bool:
    root = skill_root.resolve()
    try:
        markdown_path.resolve().relative_to(root)
    except ValueError:
        findings.add('S04', 'BLOCKER', 'fail', markdown_path.relative_to(skill_root).as_posix(), f'escape={markdown_path.resolve()}', 'Reference files must resolve inside the skill root.', 'Replace the symlink with a regular file inside the skill or remove it.', 'Re-run; expect S04 pass.')
        return True
    return False


def evaluate_skill(skill_root: Path, self_test: bool = False, evals: Optional[Path] = None, skip_scripts: bool = False, include_root: bool = False, fail_on: str = 'any', strict_major: bool = False) -> Dict[str, Any]:
    findings = Findings()
    root = skill_root.resolve()
    evals = resolve_evals_path(evals, root)
    skill_md = root / 'SKILL.md'
    if not skill_md.is_file():
        findings.add('S01', 'BLOCKER', 'error', 'SKILL.md', 'missing=SKILL.md', 'A skill package must contain SKILL.md.', 'Add SKILL.md.', 'Re-run; expect S01 pass.')
        return _report(root, findings.items, include_root, fail_on, strict_major)
    try:
        text = skill_md.read_text(encoding='utf-8')
    except OSError as exc:
        findings.add('S01', 'BLOCKER', 'error', 'SKILL.md', f'read_error={exc}', 'SKILL.md must be readable.', 'Fix the file permissions/path, then re-run.', 'Re-run; expect S01 pass.')
        return _report(root, findings.items, include_root, fail_on, strict_major)
    raw, _body, parse_error = split_frontmatter(text)
    frontmatter = None
    if parse_error is None:
        try:
            frontmatter = parse_frontmatter_mapping(raw)
        except (ValueError, yaml.YAMLError) as exc:
            parse_error = str(exc)
    validate_frontmatter(frontmatter, parse_error, root, findings)
    validate_guidance_limits(root, findings)
    for markdown_path in markdown_files(root):
        if validate_symlink_safety(markdown_path, root, findings):
            continue
        validate_table_of_contents(markdown_path, root, findings)
        validate_references(markdown_path, root, findings)
    audit_scripts(root, findings, skip_scripts)
    audit_reference_depth(root, findings)
    audit_evals(findings, evals)
    if self_test:
        add_self_test_result(findings, run_boundary_self_tests())
    return _report(root, findings.items, include_root, fail_on, strict_major)


def format_text_report(report: Dict[str, Any]) -> str:
    lines = [f"Skill structure validator {report['validator_version']} exit={report['exit_code']} summary={report['summary']}"]
    for result in report['results']:
        if result['status'] in ('pass', 'not_applicable'):
            continue
        lines.append(f"[{result['status']}:{result['severity']}] {result['rule']} {result['location']}")
        lines.append(f"  evidence: {result['evidence'][:500]}")
        if result.get('remediation'):
            lines.append(f"  fix: {result['remediation'][:500]}")
        if result.get('verification'):
            lines.append(f"  verify: {result['verification'][:500]}")
    return '\n'.join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description='Validate a skill package SKILL.md, references, and scripts.')
    parser.add_argument('--skill', required=True, type=Path)
    parser.add_argument('--format', choices=('text', 'json'), default='text')
    parser.add_argument('--self-test', action='store_true')
    parser.add_argument('--strict-major', action='store_true')
    parser.add_argument('--fail-on', choices=('any', 'blocker', 'major', 'minor', 'advisory', 'none'), default='any')
    parser.add_argument('--skip-scripts', action='store_true')
    parser.add_argument('--evals', type=Path)
    parser.add_argument('--include-root', action='store_true')
    args = parser.parse_args(argv)
    try:
        evals_path = resolve_evals_path(args.evals, args.skill.resolve())
        report = evaluate_skill(args.skill, self_test=args.self_test, evals=evals_path, skip_scripts=args.skip_scripts, include_root=args.include_root, fail_on=args.fail_on, strict_major=args.strict_major)
    except (OSError, ValueError, yaml.YAMLError, json.JSONDecodeError) as exc:
        print(json.dumps({'schema_version': SCHEMA_VERSION, 'validator_version': VALIDATOR_VERSION, 'error': f'validator input failed: {exc}', 'exit_code': 2}, indent=2))
        return 2
    if args.format == 'json':
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print(format_text_report(report))
    return report['exit_code']


if __name__ == '__main__':
    raise SystemExit(main())
