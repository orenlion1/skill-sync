#!/usr/bin/env python3
"""Audit a repository against the skill ownership principle. Read-only.

The audit classifies each level-two section of the root files as a route, residual
policy, or workflow content that belongs in a skill, and lists unrouted skills, routes
without a skill, oversized skills and broken links. The classification is a heuristic
proposal for a reviewer; enforcement stays with the section allowlist in the root
contract. Nothing here writes to the target repository.

`audit --fail-on-findings` turns the report into a gate: it exits 1 on a blocking finding and
adds one suggested correction per finding, each tied to its refactor-workflow step. A naming
advisory never blocks, and a section the root contract lists under
`audit_reviewed_sections` is a reviewed exception to the workflow heuristic.

The audit also reports policy coverage: an optional policy the repository shows a concrete
signal for but has not configured. Only the docs contract has such a signal (a README that
references diagram files). Coverage is advice: it is never a finding and never blocks.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import docs_contract
import guardrails
import skill_validation

CLAUSE = ('This document routes requests to their owners. Each owner holds its workflow, '
          'guidance, and verification; follow the owner rather than restating or overriding it '
          'here. Everything else here is policy that no owner covers, and where such a policy '
          'limits an owner, the limit holds.')
DEFAULT_ROOT_FILES = ('AGENTS.md', 'CLAUDE.md')
ROOT_POLICY = 'policy/root-contract.json'
ADVISORY_SKILL_BYTES = 16 * 1024
SECTION = re.compile(r'^## (.*\S|.)', re.MULTILINE)
ROUTING_LINK = re.compile(r'\]\((?:\./)?([A-Za-z0-9_./-]+)/([a-z0-9]+(?:-[a-z0-9]+)*)/SKILL\.md\)')
ORDERED_ITEM = re.compile(r'^\s*\d+[.)]\s+')
BULLET = re.compile(r'^\s*[-*+]\s+(\S+)')
# Verbs that open an instruction. A bullet that starts with one tells the reader how to do
# something, which is what a skill owns.
IMPERATIVES = frozenset('''add apply batch bind build check commit copy create delete deploy edit
fetch include insert install keep merge open preserve publish push read record redact report
re-read rerun resolve review run save select set stage start stop tag test update use verify
wait write'''.split())
CLASS_LABELS = {'route': 'route', 'residual-policy': 'residual policy',
                'workflow': 'workflow content that belongs in a skill'}


def classify(body: str, routed_here: bool) -> tuple[str, list[str]]:
    """Return a section's class and the signals that decided it."""
    if routed_here:
        return 'route', ['links skills from a table']
    prose = guardrails.split_code(body)[0]
    fenced_blocks = sum(1 for line in body.splitlines() if guardrails.FENCE.match(line)) // 2
    ordered = sum(1 for line in prose if ORDERED_ITEM.match(line))
    imperative = sum(1 for line in prose
                     if (match := BULLET.match(line))
                     and match.group(1).strip('`*_:,.').lower() in IMPERATIVES)
    signals = []
    if ordered >= 3:
        signals.append(f'{ordered} numbered steps')
    if imperative >= 3:
        signals.append(f'{imperative} imperative bullets')
    if fenced_blocks and (ordered or imperative):
        signals.append(f'{fenced_blocks} command block(s) beside steps')
    if signals:
        return 'workflow', signals
    return 'residual-policy', ['states a limit or rule without steps']


def root_settings(repository: Path) -> tuple[list[str], str, str, list[str]]:
    """Root files, clause, skills directory and reviewed sections: from the policy when present."""
    policy_path = repository / ROOT_POLICY
    if policy_path.is_file():
        policy = json.loads(guardrails.read_regular(policy_path))
        if isinstance(policy, dict):
            files = policy.get('files')
            reviewed = policy.get('audit_reviewed_sections')
            if not (isinstance(reviewed, list) and all(isinstance(s, str) for s in reviewed)):
                reviewed = []
            if isinstance(files, list) and files and all(isinstance(f, str) for f in files):
                skills_dir = policy.get('skills_dir') or 'skills'
                for path in [*files, skills_dir]:
                    docs_contract.inside(repository, path)
                return files, policy.get('ownership_clause') or CLAUSE, skills_dir, reviewed
    return ([name for name in DEFAULT_ROOT_FILES if (repository / name).is_file()],
            CLAUSE, 'skills', [])


def _suffixes(names: list[str]) -> tuple[list[str], list[str]]:
    """Diagram base names and the suffixes every one of them has, from the files present."""
    extension = '.dot' if any(name.endswith('.dot') for name in names) else None
    bases = sorted({name[:-len(extension)] if extension else name.rsplit('.', 1)[0]
                    for name in names if not extension or name.endswith(extension)})
    shared = None
    for base in bases:
        found = {name[len(base):] for name in names
                 if name.startswith(base) and name[len(base):len(base) + 1] in ('.', '-')}
        shared = found if shared is None else shared & found
    return bases, sorted(shared or [], key=lambda suffix: (suffix.count('-'), suffix))


def policy_advisories(repository: Path) -> list[dict]:
    """Optional policies the repository shows a signal for but has not configured."""
    repository = Path(repository)
    readme = repository / 'README.md'
    try:
        policy_path = repository / ROOT_POLICY
        policy = json.loads(guardrails.read_regular(policy_path)) if policy_path.is_file() else {}
        if not isinstance(policy, dict) or policy.get('docs') is not None or not readme.is_file():
            return []
        references = [group for match in docs_contract.README_DIAGRAM.finditer(
            docs_contract.read_regular(readme)) for group in match.groups() if group]
    except (OSError, ValueError):
        return []
    if not references:
        return []
    parents = [str(Path(reference).parent.as_posix()) for reference in references]
    diagram_dir = max(sorted(set(parents)), key=parents.count)
    directory = repository / diagram_dir
    names = sorted(path.name for path in directory.iterdir()
                   if path.name.startswith('DIAGRAM-')) if directory.is_dir() else []
    bases, suffixes = _suffixes(names)
    suffixes = suffixes or ['.' + references[0].rsplit('.', 1)[-1]]
    docs = {'readme': 'README.md', 'readme_required_sections': [],
            'diagram_dir': diagram_dir, 'diagram_suffixes': suffixes,
            'routing_diagram': {'enabled': False,
                                'dot': f'{diagram_dir}/DIAGRAM-skill-routing.dot'},
            'minimum': {'diagram_sets': max(len(bases), 1),
                        'readme_diagram_references': len(references)}}
    errors = docs_contract.check(repository, docs, DEFAULT_ROOT_FILES[0])
    state = (f'it would report {len(errors)} error(s) to fix first' if errors
             else 'it passes as proposed')
    return [{'check': 'docs-contract', 'policy': f'{ROOT_POLICY} (`docs` key)',
             'file': 'README.md',
             'reason': f'README.md references {len(references)} diagram file(s) under '
                       f'`{diagram_dir}`, and nothing checks that they exist or that each '
                       f'diagram set is complete; {state}',
             'proposal': json.dumps({'docs': docs}, indent=2)}]


def audit(repository: Path) -> dict:
    repository = Path(repository)
    files, clause, skills_dir, reviewed = root_settings(repository)
    if not files:
        raise ValueError(f'no root file found in {repository}: expected '
                         + ' or '.join(DEFAULT_ROOT_FILES))
    contents = [guardrails.read_regular(repository / name) for name in files]
    text = contents[0]
    matches = list(SECTION.finditer(text))
    preamble = text[:matches[0].start()] if matches else text
    preamble_body = ' '.join(' '.join(preamble.splitlines()[1:]).split())

    routed, sections = set(), []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        body = text[match.end():end]
        links = {name for base, name in ROUTING_LINK.findall(body) if base == skills_dir}
        table_links = {name for line in body.splitlines() if line.lstrip().startswith('|')
                       for base, name in ROUTING_LINK.findall(line) if base == skills_dir}
        routed |= links
        section_class, signals = classify(body, bool(table_links))
        section = {'title': match.group(1), 'class': section_class, 'signals': signals,
                   'lines': len([line for line in body.splitlines() if line.strip()]),
                   'line': text.count('\n', 0, match.start()) + 1}
        if section_class == 'workflow' and match.group(1) in reviewed:
            section['reviewed'] = True
        sections.append(section)

    directories = guardrails.skill_dirs(repository, skills_dir)
    skills = [d.name for d in directories]
    naming_findings = []
    for directory in directories:
        path = directory / 'SKILL.md'
        relative = path.relative_to(repository).as_posix()
        try:
            fields = skill_validation.frontmatter_fields(guardrails.read_regular(path))
        except ValueError as error:
            naming_findings.append({'rule': 'NAME000', 'path': relative, 'severity': 'error',
                                    'reason': str(error),
                                    'source': skill_validation.STRUCTURE_SOURCE})
            continue
        naming_findings.extend(skill_validation.name_findings(
            fields.get('name', ''), relative, directory.name))
    baseline = None
    baseline_path = repository / guardrails.BASELINE_RELATIVE
    if baseline_path.is_file():
        baseline = guardrails.load_baseline(baseline_path)
    oversized = []
    for skill, size in guardrails.current_sizes(repository, skills_dir).items():
        limit = baseline.get(skill) if baseline is not None else ADVISORY_SKILL_BYTES
        if limit is not None and size > limit:
            oversized.append({'skill': skill, 'bytes': size, 'limit': limit,
                              'against': 'recorded baseline' if baseline is not None
                              else 'advisory threshold (no baseline recorded)'})
    return {
        'schema': 'skill-ownership-audit/v1',
        'root_files': files,
        'clause_present': preamble_body == clause,
        'root_files_identical': all(content == text for content in contents[1:]),
        'sections': sections,
        'unrouted_skills': [f'{skills_dir}/{name}' for name in skills if name not in routed],
        'routes_without_skill': [f'{skills_dir}/{name}' for name in sorted(routed)
                                 if name not in skills],
        'oversized_skills': oversized,
        'broken_links': guardrails.link_errors(repository, skills_dir),
        'naming_findings': naming_findings,
        'policy_advisories': policy_advisories(repository),
    }


def finding_count(report: dict) -> int:
    return (sum(1 for s in report['sections']
                if s['class'] == 'workflow' and not s.get('reviewed'))
            + (not report['clause_present']) + (not report['root_files_identical'])
            + len(report['unrouted_skills']) + len(report['routes_without_skill'])
            + len(report['oversized_skills']) + len(report['broken_links'])
            + len(report.get('naming_findings', [])))


def blocking_count(report: dict) -> int:
    """Findings that fail `audit --fail-on-findings`: every finding but a naming advisory."""
    return finding_count(report) - sum(
        1 for f in report.get('naming_findings', []) if f.get('severity') != 'error')


REFACTOR = 'skills/skill-ownership/references/refactor.md'
AGENT_REQUEST = 'Refactor the root files into a routing table'
DESCRIPTION = re.compile(r'^description:(.*)', re.MULTILINE)


def _routing_row(repository: Path, path: str) -> str:
    """A proposed routing row for an unrouted skill, from its own description."""
    situation = '<request or situation>'
    try:
        head = guardrails.read_regular(repository / path / 'SKILL.md').split('\n---', 1)[0]
        match = DESCRIPTION.search(head)
        if match:
            sentence = match.group(1).strip().strip('"\'').split('. ', 1)[0].rstrip('.')
            situation = sentence.replace('|', '\\|') or situation
    except (OSError, ValueError):
        pass
    return f'| {situation} | [{Path(path).name}]({path}/SKILL.md) |'


def _line_of(repository: Path, name: str, needle: str) -> int:
    try:
        for number, line in enumerate(guardrails.read_regular(repository / name).splitlines(), 1):
            if needle in line:
                return number
    except (OSError, ValueError):
        pass
    return 1


def corrections(report: dict, repository: Path) -> list[dict]:
    """One proposed correction per finding: where it is and what the refactor workflow does."""
    repository = Path(repository)
    files = report['root_files']
    first = files[0]
    roots = ' and '.join(f'`{name}`' for name in files)
    found: list[dict] = []

    def add(title, file, line, message, blocking=True, block=None, quiet=False):
        found.append({'title': title, 'file': file, 'line': line, 'message': message,
                      'blocking': blocking, 'block': block, 'quiet': quiet})

    if not report['clause_present']:
        add('Ownership clause missing', first, 1,
            f'Refactor step 3: open {roots} with one title and the ownership clause, verbatim, '
            'with nothing else above the first section.', block=CLAUSE)
    if not report['root_files_identical']:
        others = ', '.join(f'`{name}`' for name in files[1:])
        add('Root files differ', files[1] if len(files) > 1 else first, 1,
            f'Refactor step 3: reconcile them, then copy `{first}` over {others} so they are '
            'byte-identical.')
    for section in report['sections']:
        if section['class'] == 'workflow' and not section.get('reviewed'):
            add(f'Workflow in root section "{section["title"]}"', first, section.get('line', 1),
                f'{"; ".join(section["signals"])}. Refactor step 5: move the steps into the '
                'skill that owns the work, or a new skill when none does, and leave a routing '
                'row and at most one limiting sentence behind. If a reviewer finds the section '
                'only states a limit, list its title under `audit_reviewed_sections` in '
                f'`{ROOT_POLICY}`.')
    for path in report['unrouted_skills']:
        add(f'Unrouted skill `{path}`', f'{path}/SKILL.md', 1,
            f'Refactor step 4: add this row to the routing table in {roots}, then adjust the '
            'wording.', block=_routing_row(repository, path))
    for path in report['routes_without_skill']:
        add(f'Route without a skill `{path}`', first,
            _line_of(repository, first, f'{path}/SKILL.md'),
            f'Refactor step 4: remove that row from {roots}, or point it at the skill that now '
            'owns the request.')
    for item in report['oversized_skills']:
        add(f'Oversized skill `{item["skill"]}`', f'{item["skill"]}/SKILL.md', 1,
            f'{item["bytes"]} bytes, over {item["limit"]} ({item["against"]}). Move detail from '
            '`SKILL.md` into its references; record deliberate growth with `ratchet --record`.')
    for item in report['broken_links']:
        source = item.split(' links to ', 1)[0]
        add('Broken link', source if (repository / source).is_file() else first, 1,
            f'{item}. Correct the target or remove the link.')
    for finding in report.get('naming_findings', []):
        add(f'Naming {finding["rule"]} ({finding["severity"]})', finding['path'], 1,
            f'{finding["reason"]}. Refactor step 6: rename as the naming reference directs and '
            'update routes and references together.',
            blocking=finding.get('severity') == 'error')
    for advisory in report.get('policy_advisories', []):
        add(f'Optional `{advisory["check"]}` check is not configured', advisory['file'], 1,
            f'{advisory["reason"]}. To adopt it, merge this into `{ROOT_POLICY}`, list the '
            'README sections readers must always find, and run `check`. It stays optional.',
            blocking=False, block=advisory['proposal'], quiet=True)
    return found


def render_corrections(found: list[dict]) -> str:
    lines = ['', '## Suggested corrections', '',
             f'Proposals from the [refactor workflow]({REFACTOR}); review each before applying.',
             '']
    for item in found:
        advisory = '' if item['blocking'] else ' (advisory, does not block)'
        lines.append(f'- **{item["title"]}**{advisory} — {item["message"]}')
        if item['block']:
            language = 'json' if item['block'].startswith('{') else 'markdown'
            lines.extend(['', f'  ```{language}',
                          *(f'  {line}' for line in item['block'].splitlines()), '  ```'])
    if any(not item.get('quiet') for item in found):
        lines.extend(['', f'To have an agent apply them, ask: "{AGENT_REQUEST}". Then rerun '
                      '`audit --fail-on-findings` and `check`.'])
    return '\n'.join(lines) + '\n'


def annotations(found: list[dict]) -> list[str]:
    """GitHub Actions workflow commands that pin each correction to its file and line."""
    def escape(value: str, properties: bool = False) -> str:
        value = value.replace('%', '%25').replace('\r', '%0D').replace('\n', '%0A')
        return value.replace(':', '%3A').replace(',', '%2C') if properties else value
    return [f'::{"error" if item["blocking"] else "warning"} file={escape(item["file"], True)},'
            f'line={item["line"]},title={escape("Skill ownership: " + item["title"], True)}::'
            f'{escape(item["message"])}' for item in found if not item.get('quiet')]


def render_markdown(report: dict) -> str:
    lines = ['# Skill ownership audit', '',
             'Read-only. The section classes are a heuristic proposal for review, not a verdict.',
             '', f'Root files: {", ".join(report["root_files"])}', '',
             f'- Ownership clause opens the root file verbatim: '
             f'{"yes" if report["clause_present"] else "no"}',
             f'- Root files are byte-identical: '
             f'{"yes" if report["root_files_identical"] else "no"}', '',
             '## Root-file sections', '', '| Section | Class | Lines | Why |',
             '| --- | --- | --- | --- |']
    for section in report['sections']:
        label = CLASS_LABELS[section["class"]]
        if section.get('reviewed'):
            label = 'residual policy (reviewed exception to the workflow heuristic)'
        lines.append(f'| {section["title"]} | {label} | '
                     f'{section["lines"]} | {"; ".join(section["signals"])} |')

    def listing(title, items):
        lines.extend(['', f'## {title}', ''])
        lines.extend([f'- {item}' for item in items] or ['- None.'])

    listing('Unrouted skills', report['unrouted_skills'])
    listing('Routes without a skill', report['routes_without_skill'])
    listing('Oversized skills', [f'{o["skill"]}: {o["bytes"]} bytes, over {o["limit"]} '
                                 f'({o["against"]})' for o in report['oversized_skills']])
    listing('Broken links', report['broken_links'])
    listing('Skill naming', [f'{f["rule"]} ({f["severity"]}) {f["path"]}: '
                             f'{f["reason"]} ([source]({f["source"]}))'
                             for f in report.get('naming_findings', [])])
    listing('Policy coverage (advisory, never a finding)',
            [f'`{a["check"]}` is not configured: {a["reason"]}. Template: '
             f'`templates/policy/`, target: {a["policy"]}'
             for a in report.get('policy_advisories', [])])
    count = finding_count(report)
    lines.extend(['', f'{count} finding(s).' if count else 'No findings.'])
    return '\n'.join(lines) + '\n'
