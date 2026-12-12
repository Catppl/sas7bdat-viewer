from __future__ import annotations

import uuid
from collections import defaultdict
from contextlib import closing
from dataclasses import replace

from ..filter_engine import quote_identifier
from ..table_artifacts import write_artifact_bundle
from ..temp_manager import TempManager
from .engine import (
    TOTAL_KEY,
    AeTableEngine,
    MissingTreatmentError,
    _canon,
    _display,
    _hierarchy_value,
    _key,
    _missing,
)
from .worst_grade_configuration import build_ae_worst_grade_configuration
from .worst_grade_models import AeWorstGradeConfig
from .worst_grade_result_store import AeWorstGradeResultWriter


def _better(current, candidate):
    if current is None:
        return candidate
    if current[0] == "fatal" or candidate[0] == "missing":
        return current
    if candidate[0] == "fatal":
        return candidate
    if current[0] == "missing":
        return candidate
    return candidate if candidate[1] > current[1] else current


def _rule_key(rule) -> tuple[str, int | None]:
    return rule["type"], rule.get("rank")


def _matches(state, rule) -> bool:
    rule_type = rule["type"]
    if rule_type == "fatal":
        return state[0] == "fatal"
    if rule_type == "missing":
        return state[0] == "missing"
    if rule_type == "exact":
        return state[0] == "ranked" and state[1] == rule["rank"]
    if rule_type == "threshold":
        return state[0] == "fatal" or (
            state[0] == "ranked" and state[1] >= rule["rank"]
        )
    raise ValueError(f"Unsupported Worst Grade rule: {rule_type}.")


class AeWorstGradeEngine:
    def __init__(self, temp_manager: TempManager) -> None:
        self.temp_manager = temp_manager
        self._base_engine = AeTableEngine(temp_manager)

    @staticmethod
    def _rules(config: AeWorstGradeConfig) -> tuple[dict[str, object], ...]:
        exact = [
            {
                "type": "exact",
                "rank": level.rank,
                "raw": level.raw,
                "label": level.label,
                "order": level.order,
            }
            for level in sorted(config.grade_levels, key=lambda item: item.order)
        ]
        fatal_order = max((level.order for level in config.grade_levels), default=0) + 1
        thresholds = [
            {
                "type": "threshold",
                "rank": threshold.rank,
                "label": threshold.label,
                "order": threshold.order,
            }
            for threshold in sorted(config.thresholds, key=lambda item: item.order)
        ]
        return (
            *exact,
            {
                "type": "fatal",
                "rank": config.fatal_rank,
                "label": config.fatal_label,
                "order": fatal_order,
            },
            *thresholds,
            {
                "type": "missing",
                "rank": None,
                "label": config.missing_label,
                "order": max(
                    [fatal_order, *(item["order"] for item in thresholds)]
                )
                + 1,
            },
        )

    @staticmethod
    def _grade_counts(mapping, rules, prefix_size: int):
        counts = defaultdict(set)
        for key, state in mapping.items():
            prefix = key[:prefix_size]
            treatment_key, subject_key = key[prefix_size:]
            for rule in rules:
                if _matches(state, rule):
                    counts[(*prefix, _rule_key(rule), treatment_key)].add(subject_key)
        return counts

    def run(self, source, config: AeWorstGradeConfig, population=None, progress=None):
        if not source.cache_complete or (
            population is not None and not population.cache_complete
        ):
            raise ValueError("All AE source datasets must finish loading first.")
        config.validate(source.metadata, population.metadata if population else None)
        notify = progress or (lambda _message: None)
        run_id = uuid.uuid4().hex
        fields = self._base_engine._fields(source.metadata)
        base = config.base
        treatment = fields[base.treatment_variable.casefold()]
        subject = fields[base.subject_id_variable.casefold()]
        soc = fields[base.soc_variable.casefold()]
        pt = fields[base.pt_variable.casefold()]
        grade = fields[config.grade_variable.casefold()]
        fatal = fields[config.fatal_variable.casefold()]
        grade_by_key = {_key(level.raw): level.rank for level in config.grade_levels}
        notify("Resolving treatment levels…")
        levels = self._base_engine.resolve_treatment_levels(source, base, population)
        denominator = self._base_engine._denom(
            source, population, base, treatment, subject
        )
        rules = self._rules(config)

        any_counts = defaultdict(set)
        any_soc_counts = defaultdict(set)
        any_pt_counts = defaultdict(set)
        soc_counts = defaultdict(set)
        soc_any_pt_counts = defaultdict(set)
        pt_counts = defaultdict(set)
        overall_worst = {}
        soc_worst = {}
        pt_worst = {}
        soc_raw = {}
        pt_raw = {}
        where = f" WHERE {base.dataset_filter.sql}" if base.dataset_filter.sql else ""
        columns = (
            treatment.name,
            soc.name,
            pt.name,
            subject.name,
            grade.name,
            fatal.name,
        )
        select = ", ".join(quote_identifier(name) for name in columns)
        with closing(self._base_engine._connection(source)) as connection:
            rows = connection.execute(
                f"SELECT {select} FROM dataset{where}",
                base.dataset_filter.parameters,
            )
            for trt_value, soc_value, pt_value, sid, grade_value, fatal_value in rows:
                trt_value = _canon(trt_value)
                soc_value = _canon(soc_value)
                pt_value = _canon(pt_value)
                sid = _canon(sid)
                grade_value = _canon(grade_value)
                fatal_value = _canon(fatal_value)
                if _missing(trt_value, treatment):
                    raise MissingTreatmentError(
                        "Missing treatment values were found. Modify the Dataset Filter before running."
                    )
                if _missing(sid, subject):
                    continue
                treatment_key = _key(trt_value)
                subject_key = _key(sid)
                for count_key in (treatment_key, TOTAL_KEY):
                    any_counts[count_key].add(subject_key)
                normalized_soc = _hierarchy_value(
                    soc_value, soc, base.missing_policy_for("soc")
                )
                if normalized_soc is None:
                    continue
                soc_key = _key(normalized_soc)
                soc_raw[soc_key] = normalized_soc
                for count_key in (treatment_key, TOTAL_KEY):
                    any_soc_counts[count_key].add(subject_key)
                    soc_counts[(soc_key, count_key)].add(subject_key)
                normalized_pt = _hierarchy_value(
                    pt_value, pt, base.missing_policy_for("pt")
                )
                if normalized_pt is None:
                    continue
                pt_key = _key(normalized_pt)
                pt_raw[(soc_key, pt_key)] = normalized_pt
                for count_key in (treatment_key, TOTAL_KEY):
                    any_pt_counts[count_key].add(subject_key)
                    soc_any_pt_counts[(soc_key, count_key)].add(subject_key)
                    pt_counts[(soc_key, pt_key, count_key)].add(subject_key)
                if fatal_value == _canon(config.fatal_value):
                    state = ("fatal", config.fatal_rank)
                elif _missing(grade_value, grade):
                    state = ("missing", None)
                else:
                    rank = grade_by_key.get(_key(grade_value))
                    if rank is None:
                        raise ValueError(
                            f"Unconfigured Grade value {grade_value!r} was found in {grade.name}."
                        )
                    state = ("ranked", rank)
                for count_key in (treatment_key, TOTAL_KEY):
                    overall_key = (count_key, subject_key)
                    overall_worst[overall_key] = _better(
                        overall_worst.get(overall_key), state
                    )
                    soc_scope_key = (soc_key, count_key, subject_key)
                    soc_worst[soc_scope_key] = _better(
                        soc_worst.get(soc_scope_key), state
                    )
                    pt_scope_key = (soc_key, pt_key, count_key, subject_key)
                    pt_worst[pt_scope_key] = _better(
                        pt_worst.get(pt_scope_key), state
                    )

        overall_grade_counts = self._grade_counts(overall_worst, rules, 0)
        soc_grade_counts = self._grade_counts(soc_worst, rules, 1)
        pt_grade_counts = self._grade_counts(pt_worst, rules, 2)
        soc_labels = {
            key: _display(value) for key, value in soc_raw.items()
        }
        pt_labels = {
            key: _display(value) for key, value in pt_raw.items()
        }
        soc_order = sorted(
            soc_labels,
            key=lambda key: (
                -len(soc_counts.get((key, TOTAL_KEY), ())),
                soc_labels[key].casefold(),
            ),
        )
        pt_order = {
            soc_key: sorted(
                [pt_key for current_soc, pt_key in pt_labels if current_soc == soc_key],
                key=lambda pt_key: (
                    -len(pt_counts.get((soc_key, pt_key, TOTAL_KEY), ())),
                    pt_labels[(soc_key, pt_key)].casefold(),
                ),
            )
            for soc_key in soc_order
        }

        rows_out = []
        if base.include_any_ae:
            rows_out.append(
                {
                    "row_type": "any_ae",
                    "scope_type": "overall",
                    "soc": None,
                    "pt": None,
                    "item": base.any_ae_label,
                    "indent": 0,
                    "counts": any_counts,
                }
            )
        rows_out.extend(
            (
                {
                    "row_type": "any_soc",
                    "scope_type": "overall",
                    "soc": None,
                    "pt": None,
                    "item": "Any system organ class",
                    "indent": 0,
                    "counts": any_soc_counts,
                },
                {
                    "row_type": "any_pt",
                    "scope_type": "overall",
                    "soc": None,
                    "pt": None,
                    "item": "Any preferred term",
                    "indent": 1,
                    "counts": any_pt_counts,
                },
            )
        )
        for rule in rules:
            rows_out.append(
                {
                    "row_type": "overall_grade",
                    "scope_type": "overall",
                    "soc": None,
                    "pt": None,
                    "grade_rule": rule,
                    "item": rule["label"],
                    "indent": 2,
                    "counts": {
                        treatment_key: subjects
                        for (rule_key, treatment_key), subjects in overall_grade_counts.items()
                        if rule_key == _rule_key(rule)
                    },
                }
            )
        for soc_key in soc_order:
            soc_value = soc_raw[soc_key]
            rows_out.append(
                {
                    "row_type": "soc",
                    "scope_type": "soc",
                    "soc": soc_value,
                    "pt": None,
                    "item": soc_labels[soc_key],
                    "indent": 0,
                    "counts": {
                        treatment_key: subjects
                        for (current_soc, treatment_key), subjects in soc_counts.items()
                        if current_soc == soc_key
                    },
                }
            )
            rows_out.append(
                {
                    "row_type": "soc_any_pt",
                    "scope_type": "soc",
                    "soc": soc_value,
                    "pt": None,
                    "item": "Any preferred term",
                    "indent": 1,
                    "counts": {
                        treatment_key: subjects
                        for (current_soc, treatment_key), subjects in soc_any_pt_counts.items()
                        if current_soc == soc_key
                    },
                }
            )
            for rule in rules:
                rows_out.append(
                    {
                        "row_type": "soc_grade",
                        "scope_type": "soc",
                        "soc": soc_value,
                        "pt": None,
                        "grade_rule": rule,
                        "item": rule["label"],
                        "indent": 2,
                        "counts": {
                            treatment_key: subjects
                            for (
                                current_soc,
                                rule_key,
                                treatment_key,
                            ), subjects in soc_grade_counts.items()
                            if current_soc == soc_key and rule_key == _rule_key(rule)
                        },
                    }
                )
            for pt_key in pt_order[soc_key]:
                pt_value = pt_raw[(soc_key, pt_key)]
                rows_out.append(
                    {
                        "row_type": "pt",
                        "scope_type": "pt",
                        "soc": soc_value,
                        "pt": pt_value,
                        "item": pt_labels[(soc_key, pt_key)],
                        "indent": 1,
                        "counts": {
                            treatment_key: subjects
                            for (
                                current_soc,
                                current_pt,
                                treatment_key,
                            ), subjects in pt_counts.items()
                            if current_soc == soc_key and current_pt == pt_key
                        },
                    }
                )
                for rule in rules:
                    rows_out.append(
                        {
                            "row_type": "pt_grade",
                            "scope_type": "pt",
                            "soc": soc_value,
                            "pt": pt_value,
                            "grade_rule": rule,
                            "item": rule["label"],
                            "indent": 2,
                            "counts": {
                                treatment_key: subjects
                                for (
                                    current_soc,
                                    current_pt,
                                    rule_key,
                                    treatment_key,
                                ), subjects in pt_grade_counts.items()
                                if current_soc == soc_key
                                and current_pt == pt_key
                                and rule_key == _rule_key(rule)
                            },
                        }
                    )
        resolved_hierarchy = [
            {
                key: value
                for key, value in row.items()
                if key not in {"counts"}
            }
            for row in rows_out
        ]
        subject_scope_rows = []
        for (treatment_key, subject_key), state in overall_worst.items():
            subject_scope_rows.append(
                (
                    treatment_key,
                    "overall",
                    "null",
                    "null",
                    subject_key,
                    state[0],
                    state[1],
                )
            )
        for (soc_key, treatment_key, subject_key), state in soc_worst.items():
            subject_scope_rows.append(
                (
                    treatment_key,
                    "soc",
                    soc_key,
                    "null",
                    subject_key,
                    state[0],
                    state[1],
                )
            )
        for (soc_key, pt_key, treatment_key, subject_key), state in pt_worst.items():
            subject_scope_rows.append(
                (
                    treatment_key,
                    "pt",
                    soc_key,
                    pt_key,
                    subject_key,
                    state[0],
                    state[1],
                )
            )

        directory = self.temp_manager.create_dataset_directory()
        writer = AeWorstGradeResultWriter(directory / "dataset.sqlite", levels, config)
        try:
            writer.add_subject_scope_rows(subject_scope_rows)
            for row in rows_out:
                writer.add_row(row, row["counts"], denominator)
            configuration_path = directory / "ae_worst_grade_config.json"
            configuration = build_ae_worst_grade_configuration(
                source,
                config,
                population,
                levels,
                resolved_hierarchy,
            )
            write_artifact_bundle(configuration, configuration_path, run_id=run_id)
            return replace(
                writer.finish(directory, source),
                configuration_path=configuration_path,
            )
        except BaseException:
            writer.abort(self.temp_manager, directory)
            raise


__all__ = ["AeWorstGradeEngine"]
