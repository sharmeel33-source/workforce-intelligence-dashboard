"""Write a Power BI Project (PBIP): a TMDL semantic model and a PBIR report.

Small, dependency-free helpers. Project-specific tables, measures and pages are
defined in build_pbip.py.
"""
from __future__ import annotations

import json
import shutil
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from textwrap import dedent

SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/"
TYPES = {"text": ("string", "type text"), "int": ("int64", "Int64.Type"),
         "num": ("double", "type number"), "date": ("dateTime", "type date"),
         "bool": ("boolean", "type logical")}
FORMATS = {"int": "#,0", "pct": "0.0%", "money": "#,0", "dec": "#,0.0", "date": "yyyy-mm-dd", "text": None}


# --------------------------------------------------------------------------- model
@dataclass
class Table:
    """An import table: columns as (name, type[, sort_by]) and its Power Query."""
    name: str
    columns: list[tuple]
    m: str
    description: str = ""
    measures: list[tuple] = field(default_factory=list)  # (name, dax, format, folder, description)
    date_table: str | None = None                        # key column of a marked date table
    hidden: bool = False


def quote(name: str) -> str:
    """Quote a TMDL name when it contains anything but letters, digits or _."""
    return name if name.replace("_", "").isalnum() and name.isascii() else "'" + name.replace("'", "''") + "'"


def _block(text: str, tabs: int) -> str:
    return "\n".join(("\t" * tabs + line) if line.strip() else "" for line in dedent(text).strip("\n").split("\n"))


def table_tmdl(table: Table) -> str:
    """One tables/<name>.tmdl file."""
    out = [f"/// {table.description}"] if table.description else []
    out.append(f"table {quote(table.name)}")
    if table.hidden:
        out.append("\tisHidden")
    if table.date_table:
        out.append("\tdataCategory: Time")
    for name, dax, fmt, folder, description in table.measures:
        body = dedent(dax).strip("\n")
        out += ["", f"\t/// {description}"]
        if "\n" in body:
            out += [f"\tmeasure {quote(name)} =", _block(body, 3)]
        else:
            out.append(f"\tmeasure {quote(name)} = {body.strip()}")
        dynamic = fmt.startswith("=")   # a DAX expression that picks the format at run time
        if not dynamic and FORMATS.get(fmt):
            out.append(f"\t\tformatString: {FORMATS[fmt]}")
        out.append(f"\t\tdisplayFolder: {folder}")
        if dynamic:                     # a child object, so it must follow the measure's properties
            out += ["", f"\t\tformatStringDefinition = {fmt[1:]}"]
    for column in table.columns:
        name, kind = column[0], column[1]
        out += ["", f"\tcolumn {quote(name)}", f"\t\tdataType: {TYPES[kind][0]}"]
        if name == table.date_table:
            out.append("\t\tisKey")
        if kind == "date":
            out.append("\t\tformatString: yyyy-mm-dd")
        if name.endswith("_id") or name.endswith("_key"):
            out.append("\t\tisHidden")
        out += ["\t\tsummarizeBy: none", f"\t\tsourceColumn: {name}"]
        if len(column) > 2:
            out.append(f"\t\tsortByColumn: {quote(column[2])}")
    out += ["", f"\tpartition {quote(table.name)} = m", "\t\tmode: import", "\t\tsource =",
            _block(table.m, 4), ""]
    return "\n".join(out)


def typed(step: str, columns: list[tuple]) -> str:
    """M expression that sets every column's type (always en-US)."""
    pairs = ", ".join(f'{{"{c[0]}", {TYPES[c[1]][1]}}}' for c in columns)
    return f'Table.TransformColumnTypes({step}, {{{pairs}}}, "en-US")'


def write_model(folder: Path, name: str, tables: list[Table], relationships: list[tuple],
                expressions: dict[str, str]) -> None:
    """relationships: (from 'Table.column', to 'Table.column', active)."""
    definition = folder / "definition"
    shutil.rmtree(definition, ignore_errors=True)
    (definition / "tables").mkdir(parents=True)

    def save(path: Path, text: str) -> None:
        path.write_text(text, encoding="utf-8", newline="\n")

    save(folder / "definition.pbism", json.dumps(
        {"$schema": SCHEMA + "item/semanticModel/definitionProperties/1.0.0/schema.json",
         "version": "4.2", "settings": {}}, indent=2))
    save(definition / "database.tmdl", f"database {quote(name)}\n\tcompatibilityLevel: 1601\n")
    model = ["model Model", "\tculture: en-US", "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
             "\tsourceQueryCulture: en-US",
             # local project files only: lets Power Query merge them without privacy prompts
             "\tdataAccessOptions", "\t\tfastCombine", "", "annotation __PBI_TimeIntelligenceEnabled = 0", ""]
    model += [f"ref table {quote(t.name)}" for t in tables] + [""]
    save(definition / "model.tmdl", "\n".join(model))

    parts = []
    for ename, body in expressions.items():
        if "\n" in body.strip():
            parts.append(f"expression {ename} =\n{_block(body, 2)}\n")
        else:
            parts.append(f"expression {ename} = {body.strip()}\n")
    save(definition / "expressions.tmdl", "\n".join(parts))

    lines = []
    for source, target, active in relationships:
        (st, sc), (tt, tc) = source.split("."), target.split(".")
        lines += [f"relationship {st}_{sc}_{tt}", f"\tfromColumn: {quote(st)}.{quote(sc)}",
                  f"\ttoColumn: {quote(tt)}.{quote(tc)}"]
        if not active:
            lines.append("\tisActive: false")
        lines.append("")
    save(definition / "relationships.tmdl", "\n".join(lines))
    for table in tables:
        save(definition / "tables" / f"{table.name}.tmdl", table_tmdl(table))


# --------------------------------------------------------------------------- report
def _lit(value: str) -> dict:
    return {"expr": {"Literal": {"Value": value}}}


def _str(value: str) -> dict:
    return _lit("'" + value.replace("'", "''") + "'")


def col(ref: str) -> dict:
    """'Table.column' -> column field."""
    table, column = ref.split(".", 1)
    return {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": column}}


def msr(name: str, table: str = "_Measures") -> dict:
    return {"Measure": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}}


LABELS = {"employee_id": "Employee ID", "increment_pct": "Increase %", "target_achievement_pct": "Target met %",
          "KPI": "KPI", "service_band": "Length of service"}


def label(column: str) -> str:
    """'hire_date' -> 'Hire date' (what a reader sees instead of the column name)."""
    return LABELS.get(column, column.replace("_", " ")[:1].upper() + column.replace("_", " ")[1:])


def _projection(spec: str, mark_active: bool = True) -> dict:
    """'[Measure]' or 'Table.column' -> PBIR projection."""
    if spec.startswith("["):
        name = spec.strip("[]")
        return {"field": msr(name), "queryRef": f"_Measures.{name}", "nativeQueryRef": name}
    name = spec.split(".", 1)[1]
    projection = {"field": col(spec), "queryRef": spec, "nativeQueryRef": name, "displayName": label(name)}
    if mark_active:          # in tables, marking some fields active hides the others
        projection["active"] = True
    return projection


class Visual(dict):
    """A visual: type, position, data roles and a title."""


def visual(kind: str, pos: tuple, roles: dict | None = None, title: str = "", sort: tuple | None = None,
           objects: dict | None = None, sync: str | None = None, link_back: bool = False,
           exclude: tuple | None = None) -> Visual:
    body: dict = {"visualType": kind, "drillFilterOtherVisuals": True}
    if roles:
        body["query"] = {"queryState": {role: {"projections": [_projection(s, kind != "tableEx") for s in specs]}
                                        for role, specs in roles.items()}}
        if sort:
            body["query"]["sortDefinition"] = {"sort": [{"field": _projection(sort[0])["field"],
                                                         "direction": sort[1]}]}
    if objects:
        body["objects"] = objects
    container: dict = {}
    if title:
        container["title"] = [{"properties": {"show": _lit("true"), "text": _str(title)}}]
    if link_back:
        container["visualLink"] = [{"properties": {"show": _lit("true"), "type": _str("Back")}}]
    if container:
        body["visualContainerObjects"] = container
    if sync:
        body["syncGroup"] = {"groupName": sync, "fieldChanges": True, "filterChanges": True}
    return Visual(pos=pos, body=body, exclude=exclude)


def exclusion_filter(column: str, value: str) -> dict:
    """Visual-level filter that hides one value, e.g. ("Table.column", "'Unknown'")."""
    table, name = column.split(".", 1)
    values = {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "s"}}, "Property": name}}],
                     "Values": [[{"Literal": {"Value": value}}]]}}
    return {"filters": [{"name": f"exclude_{name}", "field": col(column), "type": "Categorical", "filter": {
        "Version": 2, "From": [{"Name": "s", "Entity": table, "Type": 0}],
        "Where": [{"Condition": {"Not": {"Expression": values}}}]}}]}


def text(pos: tuple, content: str, size: int = 20, bold: bool = True, color: str = "#1F2A44") -> Visual:
    run = {"value": content, "textStyle": {"fontSize": f"{size}pt", "color": color,
                                           "fontWeight": "bold" if bold else "normal"}}
    return visual("textbox", pos, objects={"general": [{"properties": {"paragraphs": [{"textRuns": [run]}]}}]})


def card(pos: tuple, measure: str, title: str) -> Visual:
    return visual("card", pos, {"Values": [f"[{measure}]"]}, title,
                  objects={"categoryLabels": [{"properties": {"show": _lit("false")}}]})


def slicer(pos: tuple, column: str, title: str, sync: str | None = None, selected: str | None = None,
           single: bool = False) -> Visual:
    """Dropdown slicer; `selected` is a PBIR literal such as 2026L or 'Sales'."""
    objects: dict = {"data": [{"properties": {"mode": _str("Dropdown")}}],
                     "header": [{"properties": {"show": _lit("false")}}]}
    if single:
        objects["selection"] = [{"properties": {"strictSingleSelect": _lit("true")}}]
    if selected:
        table, column_name = column.split(".", 1)
        condition = {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "s"}},
                                                        "Property": column_name}}],
                            "Values": [[{"Literal": {"Value": selected}}]]}}
        objects["general"] = [{"properties": {"filter": {"filter": {
            "Version": 2, "From": [{"Name": "s", "Entity": table, "Type": 0}],
            "Where": [{"Condition": condition}]}}}}]
    return visual("slicer", pos, {"Values": [column]}, title, objects=objects, sync=sync)


@dataclass
class Page:
    name: str
    title: str
    visuals: list
    drill_field: str | None = None  # 'Table.column' makes this a hidden drill-through page
    keep_filters: bool = True       # False: show all history, ignoring the source page's filters


def write_report(folder: Path, model_name: str, pages: list[Page], theme: dict) -> None:
    definition = folder / "definition"
    shutil.rmtree(definition, ignore_errors=True)
    definition.mkdir(parents=True)

    def save(path: Path, data: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2), encoding="utf-8", newline="\n")

    report_schema = SCHEMA + "item/report/definition/"
    save(folder / "definition.pbir", {
        "$schema": SCHEMA + "item/report/definitionProperties/2.0.0/schema.json", "version": "4.0",
        "datasetReference": {"byPath": {"path": f"../{model_name}.SemanticModel"}}})
    save(definition / "version.json", {"$schema": report_schema + "versionMetadata/1.0.0/schema.json",
                                       "version": "2.0.0"})
    theme_file = f"{theme['name']}.json"
    save(folder / "StaticResources" / "RegisteredResources" / theme_file, theme)
    save(definition / "report.json", {
        "$schema": report_schema + "report/2.0.0/schema.json",
        "themeCollection": {"customTheme": {"name": theme_file, "reportVersionAtImport": "5.60",
                                            "type": "RegisteredResources"}},
        "resourcePackages": [{"name": "RegisteredResources", "type": "RegisteredResources",
                              "items": [{"name": theme_file, "path": theme_file, "type": "CustomTheme"}]}]})
    save(definition / "pages" / "pages.json", {
        "$schema": report_schema + "pagesMetadata/1.0.0/schema.json",
        "pageOrder": [p.name for p in pages], "activePageName": pages[0].name})

    for page in pages:
        base = definition / "pages" / page.name
        data: dict = {"$schema": report_schema + "page/2.0.0/schema.json", "name": page.name,
                      "displayName": page.title, "displayOption": "FitToPage", "height": 720, "width": 1280}
        if page.drill_field:
            filter_name = f"{page.name}_drill"
            data["visibility"] = "HiddenInViewMode"
            data["filterConfig"] = {"filters": [{"name": filter_name, "field": col(page.drill_field),
                                                 "type": "Categorical", "howCreated": "Drillthrough"}]}
            data["pageBinding"] = {"name": f"{page.name}_binding", "type": "Drillthrough",
                                   "parameters": [{"name": f"{page.name}_param", "boundFilter": filter_name}]}
            if not page.keep_filters:
                data["pageBinding"]["acceptsFilterContext"] = "None"
        save(base / "page.json", data)
        for index, item in enumerate(page.visuals):
            x, y, w, h = item["pos"]
            vid = uuid.uuid5(uuid.NAMESPACE_URL, f"{page.name}/{index}").hex[:20]
            document = {"$schema": report_schema + "visualContainer/2.0.0/schema.json", "name": vid,
                        "position": {"x": x, "y": y, "z": index, "width": w, "height": h, "tabOrder": index},
                        "visual": item["body"]}
            if item.get("exclude"):
                document["filterConfig"] = exclusion_filter(*item["exclude"])
            save(base / "visuals" / vid / "visual.json", document)


def write_project(root: Path, name: str) -> None:
    (root / f"{name}.pbip").write_text(json.dumps({
        "$schema": SCHEMA + "pbip/pbipProperties/1.0.0/schema.json", "version": "1.0",
        "artifacts": [{"report": {"path": f"{name}.Report"}}],
        "settings": {"enableAutoRecovery": True}}, indent=2), encoding="utf-8", newline="\n")


def theme(name: str) -> dict:
    """One consistent colour theme for every page."""
    return {"name": name,
            "dataColors": ["#1F6FB2", "#F28E2B", "#2E8B57", "#7A5195", "#D1495B", "#4E8098", "#B07D2B", "#6B7280"],
            "background": "#FFFFFF", "foreground": "#1F2A44", "tableAccent": "#1F6FB2",
            "good": "#2E8B57", "neutral": "#B07D2B", "bad": "#D1495B",
            "visualStyles": {
                "page": {"*": {"background": [{"color": {"solid": {"color": "#F3F5F9"}}, "transparency": 0}]}},
                "*": {"*": {
                    "background": [{"show": True, "color": {"solid": {"color": "#FFFFFF"}}, "transparency": 0}],
                    "border": [{"show": True, "color": {"solid": {"color": "#E1E5EC"}}, "radius": 8}],
                    "title": [{"fontSize": 11, "fontColor": {"solid": {"color": "#1F2A44"}}}]}},
                "textbox": {"*": {"background": [{"show": False}], "border": [{"show": False}]}}}}
