---
epoch: 1796294660306
mode: agent
backendId: claude
sessionId: "ceb6cab2-a852-483e-825f-03a98b1f3902"
topic: "Alright, for the todo list, can I somehow get a split collum…"
tags:
  - copilot-conversation
usage: '{"usedTokens":51853,"contextWindow":1000000,"inputTokens":2,"outputTokens":3,"cacheReadTokens":50863,"cacheWriteTokens":985,"updatedAt":1796295017484}'
---

**user**: Alright, for the todo list, can I somehow get a split collumn where the scheduled date is and the deadlines are, so it's not just below the task name
[Timestamp: 2026/12/03 11:44:20]

**ai**: I added a **Table** view to `TaskNotes/Views/tasks-default.base`. Pick it from the view dropdown at the top of the base. Each item gets its own column, in this order: task name, priority, scheduled, due, how long until the deadline ("3 days" / "2 days overdue"), and project.

- **What you lose:** a table isn't TaskNotes' own view, so there are no checkboxes, task-card menus or drag-to-reorder. You can still change status, dates and priority by clicking the cell. To mark a task done, set its status.
- **Choices I made:** it hides done tasks, groups by status like "My view" does, and sorts by priority, then deadline, then scheduled date. You can drag columns or change the sort in the view's menu.

If you'd rather keep the TaskNotes card view and just move the dates over to the right, a CSS snippet could probably do that. Say if you want me to try it.
[Timestamp: 2026/12/03 11:44:20]

**user**: I want to edit the manual order view, to edit it so it looks the same but with the split collumn
[Timestamp: 2026/12/03 11:46:29]

**ai**: 
[Timestamp: 2026/12/03 11:46:29]

**user**: I want to edit the manual order view, to edit it so it looks the same but with the split collumn. It's a TaskNotes extension view, that needs to be edited
[Timestamp: 2026/12/03 11:47:07]

**ai**: The view's own settings don't include a column layout, so I'm checking how TaskNotes builds each task card. That way a CSS snippet can move the dates into a column on the right.The TaskNotes list view has no layout setting, so the fix is a CSS snippet that only affects TaskNotes list views. I'm writing it now.I couldn't do this in the `.base` file. TaskNotes' list view (`tasknotesTaskList`) has no layout or column setting: the `.base` only decides *which* properties appear, not *where*. So I added a CSS snippet that moves the dates out of the line under the task name. Everything else on the card stays as it was.

**What I changed:**
- **New file:** `.obsidian/snippets/tasknotes-date-columns.css`. It takes the scheduled date and the deadline off the line under the name. Scheduled becomes a column on the right with the deadline in a second column to the far right, each centred on the task row.
- **Turned it on** in `.obsidian/appearance.json`.

**Things to know:**
- I haven't seen it rendered yet. If nothing changes, Obsidian may need a reload, or check that **tasknotes-date-columns** is switched on under Settings → Appearance → CSS snippets.
- It applies to every TaskNotes list view in your bases, not only Manual Order, because CSS can't tell those views apart. Kanban and calendar cards aren't affected.
- Each column is 8.5rem wide. If date labels get cut off, change `--tn-date-col-width` at the top of the snippet.
- A task with no scheduled date or no deadline just leaves that column empty.

Tell me how it looks or send a screenshot, and I'll adjust widths or alignment. Separately, the Table view I added earlier is still in the base (unless you've removed it); I can delete it if you don't need it.
[Timestamp: 2026/12/03 11:47:07]