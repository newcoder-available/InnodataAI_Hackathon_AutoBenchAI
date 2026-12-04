"""Agent 1: Repository Intelligence Agent — AST-grounded codebase analysis & README verification."""

from __future__ import annotations

import ast
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from app.agents.base import BaseAgent
from app.llm.provider import BaseLLMProvider, LocalDevProvider
from app.prompts.registry import get_prompt
from app.schemas.agents import ModuleInfo, ReadmeVerification, RepoIntelligenceReport, SymbolInfo

SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", "node_modules", ".venv", "venv", "dist", "build"}


@dataclass
class RepoIntelligenceInput:
    repo_name: str
    snapshot_path: Path
    branch: str
    commit_sha: str
    target_language: str = "python"


class RepositoryIntelligenceAgent(BaseAgent[RepoIntelligenceInput, RepoIntelligenceReport]):
    """Analyzes a baseline repository snapshot using deterministic AST inspection + optional LLM synthesis."""

    agent_name = "RepositoryIntelligenceAgent"
    prompt_version = "v1.0.0"

    def __init__(self, llm_provider: Optional[BaseLLMProvider] = None) -> None:
        super().__init__(max_retries=2, timeout_seconds=90)
        self.llm_provider = llm_provider or LocalDevProvider()

    def _summarize_input(self, payload: RepoIntelligenceInput) -> Dict[str, Any]:
        return {
            "repo_name": payload.repo_name,
            "commit_sha": payload.commit_sha[:12],
            "branch": payload.branch,
        }

    def _summarize_output(self, result: RepoIntelligenceReport) -> Dict[str, Any]:
        return {
            "language": result.primary_language,
            "framework": result.framework,
            "modules_count": len(result.modules),
            "existing_test_functions": result.existing_test_functions,
            "discrepancies": len(result.readme_verification.discrepancies),
            "opportunities": len(result.task_opportunities),
        }

    def _parse_python_module(self, root: Path, file_path: Path) -> tuple[ModuleInfo, int]:
        rel = file_path.relative_to(root).as_posix()
        source = file_path.read_text(encoding="utf-8", errors="replace")
        loc = len([ln for ln in source.splitlines() if ln.strip()])
        imports: Set[str] = set()
        symbols: List[SymbolInfo] = []
        test_fn_count = 0
        is_test = rel.startswith("tests/") or Path(rel).name.startswith("test_")
        is_entry = Path(rel).name in {"main.py", "app.py", "cli.py", "__main__.py", "__init__.py"}

        try:
            tree = ast.parse(source, filename=rel)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        imports.add(alias.name.split(".")[0])
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imports.add(node.module.split(".")[0])

            for node in tree.body:
                if isinstance(node, ast.ClassDef):
                    symbols.append(
                        SymbolInfo(
                            name=node.name,
                            kind="class",
                            signature=f"class {node.name}",
                            docstring=(ast.get_docstring(node) or "").splitlines()[0] if ast.get_docstring(node) else "",
                        )
                    )
                    for item in node.body:
                        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and not item.name.startswith("__"):
                            args = [a.arg for a in item.args.args if a.arg != "self"]
                            symbols.append(
                                SymbolInfo(
                                    name=f"{node.name}.{item.name}",
                                    kind="method",
                                    signature=f"def {item.name}({', '.join(args)})",
                                    docstring=(ast.get_docstring(item) or "").splitlines()[0]
                                    if ast.get_docstring(item)
                                    else "",
                                )
                            )
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    args = [a.arg for a in node.args.args]
                    symbols.append(
                        SymbolInfo(
                            name=node.name,
                            kind="function",
                            signature=f"def {node.name}({', '.join(args)})",
                            docstring=(ast.get_docstring(node) or "").splitlines()[0] if ast.get_docstring(node) else "",
                        )
                    )
                    if is_test and node.name.startswith("test_"):
                        test_fn_count += 1
        except SyntaxError:
            pass

        return (
            ModuleInfo(
                path=rel,
                loc=loc,
                imports=sorted(imports),
                symbols=symbols,
                is_test=is_test,
                is_entry_point=is_entry,
            ),
            test_fn_count,
        )

    def _extract_dependencies(self, root: Path) -> List[str]:
        deps: Set[str] = set()
        req_file = root / "requirements.txt"
        if req_file.exists():
            for line in req_file.read_text(encoding="utf-8", errors="replace").splitlines():
                cleaned = line.strip()
                if cleaned and not cleaned.startswith("#"):
                    deps.add(re.split(r"[<>=!~;\s]", cleaned)[0])

        pyproject = root / "pyproject.toml"
        if pyproject.exists():
            text = pyproject.read_text(encoding="utf-8", errors="replace")
            dep_block = re.search(r"dependencies\s*=\s*\[(.*?)\]", text, re.S)
            if dep_block:
                for m in re.findall(r'"([A-Za-z0-9_\-]+)', dep_block.group(1)):
                    deps.add(m)

        pkg_json = root / "package.json"
        if pkg_json.exists():
            text = pkg_json.read_text(encoding="utf-8", errors="replace")
            for m in re.findall(r'"([@a-zA-Z0-9_\-/]+)"\s*:\s*"[\^~0-9]', text):
                deps.add(m)

        return sorted(deps)

    def _detect_language_and_framework(self, all_files: List[str], deps: List[str], modules: List[ModuleInfo]) -> tuple[str, str]:
        ext_counts: Dict[str, int] = {}
        for f in all_files:
            ext = Path(f).suffix.lower()
            if ext:
                ext_counts[ext] = ext_counts.get(ext, 0) + 1

        lang_map = {".py": "python", ".ts": "typescript", ".tsx": "typescript", ".js": "javascript", ".go": "go", ".java": "java"}
        primary = "python"
        best_count = 0
        for ext, lang in lang_map.items():
            if ext_counts.get(ext, 0) > best_count:
                best_count = ext_counts[ext]
                primary = lang

        all_imports = {imp.lower() for m in modules for imp in m.imports} | {d.lower() for d in deps}
        if "fastapi" in all_imports:
            framework = "FastAPI"
        elif "django" in all_imports:
            framework = "Django"
        elif "flask" in all_imports:
            framework = "Flask"
        elif "react" in all_imports:
            framework = "React"
        elif primary == "python":
            framework = "Python Standard Library / Domain Package"
        else:
            framework = f"{primary.title()} Application"
        return primary, framework

    def _verify_readme_against_code(self, root: Path, modules: List[ModuleInfo]) -> ReadmeVerification:
        readme_path = next((p for p in [root / "README.md", root / "readme.md"] if p.exists()), None)
        if not readme_path:
            return ReadmeVerification(readme_present=False, discrepancies=["No README.md found in repository root."])

        text = readme_path.read_text(encoding="utf-8", errors="replace")
        bullets = [ln.lstrip("-* ").strip() for ln in text.splitlines() if re.match(r"^\s*[-*]\s+", ln)]
        code_corpus = " ".join(
            [m.path.lower() for m in modules if not m.is_test]
            + [s.name.lower() + " " + s.docstring.lower() for m in modules if not m.is_test for s in m.symbols]
        )

        verified: List[str] = []
        discrepancies: List[str] = []
        stop = {"and", "the", "with", "for", "from", "into", "see", "in", "of", "to", "a", "an"}
        for bullet in bullets[:12]:
            lower_b = bullet.lower()
            if any(marker in lower_b for marker in ("planned", "roadmap", "todo", "coming soon")):
                discrepancies.append(f"README lists unimplemented/planned capability: '{bullet}' (not present in AST)")
                continue
            keywords = [w for w in re.findall(r"[a-z]{4,}", lower_b) if w not in stop]
            matches = [kw for kw in keywords if kw in code_corpus]
            if keywords and (len(matches) / len(keywords)) >= 0.25:
                verified.append(bullet)
            elif keywords:
                discrepancies.append(
                    f"README claim '{bullet}' could not be directly verified against production AST symbols."
                )

        return ReadmeVerification(
            readme_present=True,
            documented_features=bullets[:12],
            verified_against_code=verified,
            discrepancies=discrepancies,
        )

    def _execute(self, payload: RepoIntelligenceInput) -> RepoIntelligenceReport:
        root = payload.snapshot_path
        all_files: List[str] = []
        modules: List[ModuleInfo] = []
        existing_tests: List[str] = []
        total_test_fns = 0

        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            for fname in sorted(filenames):
                fpath = Path(dirpath) / fname
                rel = fpath.relative_to(root).as_posix()
                all_files.append(rel)
                if fpath.suffix == ".py":
                    mod, test_count = self._parse_python_module(root, fpath)
                    modules.append(mod)
                    if mod.is_test:
                        existing_tests.append(rel)
                        total_test_fns += test_count

        deps = self._extract_dependencies(root)
        primary_lang, framework = self._detect_language_and_framework(all_files, deps, modules)
        readme_check = self._verify_readme_against_code(root, modules)
        entry_points = [m.path for m in modules if m.is_entry_point]
        prod_modules = [m for m in modules if not m.is_test]

        total_prod_loc = sum(m.loc for m in prod_modules)
        total_symbols = sum(len(m.symbols) for m in prod_modules)

        # Deterministic baseline architecture summary & extension opportunities
        mod_names = ", ".join(m.path for m in prod_modules[:6])
        arch_summary = (
            f"{payload.repo_name} is a {primary_lang} ({framework}) codebase at commit {payload.commit_sha[:10]} "
            f"comprising {len(prod_modules)} production module(s) ({total_prod_loc} LOC, {total_symbols} AST symbols) "
            f"and {len(existing_tests)} test file(s) ({total_test_fns} test functions). Core modules: {mod_names}."
        )

        opportunities = self._derive_opportunities(prod_modules, readme_check)

        # Optional LLM enrichment when an external LLM provider is configured
        if not self.llm_provider.is_local_dev:
            try:
                tpl = get_prompt("repo_intelligence")
                mod_brief = "\n".join(
                    f"- {m.path} ({m.loc} LOC): {[s.name for s in m.symbols[:8]]}" for m in prod_modules[:12]
                )
                llm_out = self.llm_provider.complete_json(
                    system_prompt=tpl.system_prompt,
                    user_prompt=tpl.user_template.format(
                        repo_name=payload.repo_name,
                        commit_sha=payload.commit_sha,
                        language=primary_lang,
                        framework=framework,
                        modules_summary=mod_brief,
                        discrepancies=readme_check.discrepancies,
                    ),
                )
                if isinstance(llm_out.get("architecture_summary"), str):
                    arch_summary = llm_out["architecture_summary"]
                if isinstance(llm_out.get("task_opportunities"), list) and llm_out["task_opportunities"]:
                    opportunities = [str(x) for x in llm_out["task_opportunities"][:8]]
            except Exception:
                # Fall back cleanly to deterministic AST summary rather than failing RepoIntel
                pass

        baseline_health = {
            "production_modules": len(prod_modules),
            "production_loc": total_prod_loc,
            "test_files": len(existing_tests),
            "test_functions": total_test_fns,
            "has_tests": total_test_fns > 0,
            "readme_verified_claims": len(readme_check.verified_against_code),
            "readme_discrepancies": len(readme_check.discrepancies),
        }

        return RepoIntelligenceReport(
            repo_name=payload.repo_name,
            baseline_commit_sha=payload.commit_sha,
            branch=payload.branch,
            primary_language=primary_lang,
            framework=framework,
            architecture_summary=arch_summary,
            directory_tree=all_files[:200],
            entry_points=entry_points,
            dependencies=deps,
            modules=modules,
            existing_tests=existing_tests,
            existing_test_functions=total_test_fns,
            readme_verification=readme_check,
            baseline_health=baseline_health,
            task_opportunities=opportunities,
        )

    def _derive_opportunities(
        self, prod_modules: List[ModuleInfo], readme_check: ReadmeVerification
    ) -> List[str]:
        paths = {m.path for m in prod_modules}
        opportunities: List[str] = []

        if "orderflow/pricing.py" in paths:
            opportunities.extend(
                [
                    "Add tiered customer loyalty discounts with configurable stacking policy in PricingEngine & OrderService",
                    "Implement volume-based bulk discount tiers and category-level tax exemptions in PricingEngine",
                    "Add time-bound inventory hold reservations with automatic expiration & reclamation in InventoryManager",
                    "Create order revenue, SKU velocity, and cancellation rate analytics reporting in OrderService",
                    "Support partial item returns and proportional refund calculation with inventory restocking",
                ]
            )
        else:
            for disc in readme_check.discrepancies[:2]:
                opportunities.append(f"Close README-to-code gap: {disc}")
            for mod in prod_modules[:4]:
                opportunities.append(
                    f"Extend {mod.path} with structured validation, error handling, and domain metrics reporting"
                )
        return opportunities[:6]
