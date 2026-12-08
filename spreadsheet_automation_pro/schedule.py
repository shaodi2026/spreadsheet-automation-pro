"""Schedule generation: cron, Windows Task Scheduler XML, JSON task runner."""
from __future__ import annotations
import json
from pathlib import Path
from .io_utils import read_csv, write_csv, write_json, read_json
from .clean import clean_pipeline

def cron_expression(frequency="daily", hour=9, minute=0, weekday=1, day=1):
    if frequency=="hourly": return f"{minute} * * * *"
    if frequency=="daily": return f"{minute} {hour} * * *"
    if frequency=="weekly": return f"{minute} {hour} * * {weekday}"
    if frequency=="monthly": return f"{minute} {hour} {day} * *"
    raise ValueError(frequency)

def windows_task_xml(name, command, arguments="", frequency="daily", hour=9, minute=0):
    start=f"2026-01-01T{hour:02d}:{minute:02d}:00"
    interval="P1D" if frequency=="daily" else "P7D" if frequency=="weekly" else "PT1H"
    return f'''<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><URI>\\{name}</URI></RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <Repetition><Interval>{interval}</Interval></Repetition>
      <StartBoundary>{start}</StartBoundary><Enabled>true</Enabled>
      <ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>
    </CalendarTrigger>
  </Triggers>
  <Actions Context="Author">
    <Exec><Command>{command}</Command><Arguments>{arguments}</Arguments></Exec>
  </Actions>
</Task>'''

def create_task_file(task_path, input_csv, output_csv, pipeline_config=None, schedule=None):
    data={"input":str(input_csv),"output":str(output_csv),"pipeline":pipeline_config or {},"schedule":schedule or {"frequency":"daily","hour":9,"minute":0}}
    write_json(task_path, data)
    return data

def run_task(task_path):
    data=read_json(task_path)
    headers, rows = read_csv(data["input"])
    headers, cleaned, info = clean_pipeline(headers, rows, data.get("pipeline",{}))
    # stringify for CSV
    str_rows=[{h:str(r.get(h,"")) for h in headers} for r in cleaned]
    write_csv(data["output"], headers, str_rows)
    return {"rows_in":len(rows),"rows_out":len(cleaned),"steps":info["steps"],"output":data["output"]}

def task_script_template(task_file="task.json"):
    return f'''#!/usr/bin/env python3
"""Auto-generated runner. Execute: python run_task.py"""
from spreadsheet_automation_pro.schedule import run_task
if __name__ == "__main__":
    result = run_task("{task_file}")
    print(result)
'''
