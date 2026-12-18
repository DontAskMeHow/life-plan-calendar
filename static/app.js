(() => {
  const MONTHS_NOM = [
    "Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
    "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь",
  ];
  const MONTHS_GEN = [
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
  ];
  const WEEKDAYS_FULL = [
    "Воскресенье", "Понедельник", "Вторник", "Среда",
    "Четверг", "Пятница", "Суббота",
  ];

  const state = {
    today: "",
    selectedDate: "",
    viewYear: 2026,
    viewMonth: 11,
    goals: {},
    reference: {},
    tasks: [],
    stats: {},
    healthStats: {},
    expandedId: null,
    editingId: null,
    movingId: null,
    followUpId: null,
    closingId: null,
    closingEditOnly: false,
    busyIds: new Set(),
    isSubmittingAdd: false,
    isCarryingOverdue: false,
    activeTab: "calendar",
  };

  const els = {
    btnToday: document.getElementById("btnToday"),
    btnTheme: document.getElementById("btnTheme"),
    btnPrevMonth: document.getElementById("btnPrevMonth"),
    btnNextMonth: document.getElementById("btnNextMonth"),
    monthTitle: document.getElementById("monthTitle"),
    calGrid: document.getElementById("calGrid"),
    dayPanel: document.getElementById("dayPanel"),
    overdueLine: document.getElementById("overdueLine"),
    overdueText: document.getElementById("overdueText"),
    btnCarryOverdue: document.getElementById("btnCarryOverdue"),
    dayTitle: document.getElementById("dayTitle"),
    dayCount: document.getElementById("dayCount"),
    taskList: document.getElementById("taskList"),
    addTaskForm: document.getElementById("addTaskForm"),
    addTitle: document.getElementById("addTitle"),
    btnAddOpts: document.getElementById("btnAddOpts"),
    btnAddSubmit: document.getElementById("btnAddSubmit"),
    addOpts: document.getElementById("addOpts"),
    addGoal: document.getElementById("addGoal"),
    addUrgent: document.getElementById("addUrgent"),
    addNote: document.getElementById("addNote"),
    tabCalendar: document.getElementById("tabCalendar"),
    tabFood: document.getElementById("tabFood"),
    tabSport: document.getElementById("tabSport"),
    tabReview: document.getElementById("tabReview"),
    reviewMetrics: document.getElementById("reviewMetrics"),
    goalsProgress: document.getElementById("goalsProgress"),
    movedPanel: document.getElementById("movedPanel"),
    topMovedList: document.getElementById("topMovedList"),
    referenceStack: document.getElementById("referenceStack"),
    btnCopySummary: document.getElementById("btnCopySummary"),
    summaryFallback: document.getElementById("summaryFallback"),
    toast: document.getElementById("toast"),
  };

  let toastTimer = null;
  function showToast(msg, opts = {}) {
    els.toast.innerHTML = "";
    const textEl = document.createElement("span");
    textEl.className = "toast-msg";
    textEl.textContent = msg;
    els.toast.appendChild(textEl);

    if (opts.actionLabel && typeof opts.onAction === "function") {
      const actionBtn = document.createElement("button");
      actionBtn.type = "button";
      actionBtn.className = "toast-action";
      actionBtn.textContent = opts.actionLabel;
      actionBtn.addEventListener("click", () => {
        clearTimeout(toastTimer);
        els.toast.classList.add("hidden");
        opts.onAction();
      });
      els.toast.appendChild(actionBtn);
    }

    els.toast.classList.remove("hidden");
    clearTimeout(toastTimer);
    const duration = Number(opts.duration) > 0 ? Number(opts.duration) : 2200;
    toastTimer = setTimeout(() => els.toast.classList.add("hidden"), duration);
  }

  function parseIsoDate(str) {
    const [y, m, d] = str.split("-").map(Number);
    return new Date(y, m - 1, d);
  }

  function toIsoDate(dt) {
    const y = dt.getFullYear();
    const m = String(dt.getMonth() + 1).padStart(2, "0");
    const d = String(dt.getDate()).padStart(2, "0");
    return `${y}-${m}-${d}`;
  }

  function addDaysIso(isoStr, days) {
    const dt = parseIsoDate(isoStr);
    return toIsoDate(new Date(dt.getFullYear(), dt.getMonth(), dt.getDate() + days));
  }

  function formatShortDate(isoStr) {
    if (!isoStr || isoStr.length < 10) return "";
    const [y, m, d] = isoStr.split("-");
    const curYear = state.today ? state.today.slice(0, 4) : "";
    return curYear && y !== curYear ? `${d}.${m}.${y}` : `${d}.${m}`;
  }

  function deriveCategoryForGoal(goalId) {
    if (goalId === "G06") return "sport";
    if (goalId === "G07" || goalId === "G08") return "bg";
    return "critical";
  }

  function jumpToTask(taskId) {
    const target = state.tasks.find((t) => t.id === taskId);
    if (!target) {
      showToast("Задача не найдена");
      return;
    }
    const dt = parseIsoDate(target.date);
    state.selectedDate = target.date;
    state.viewYear = dt.getFullYear();
    state.viewMonth = dt.getMonth();
    state.expandedId = target.id;
    state.editingId = null;
    state.movingId = null;
    state.followUpId = null;
    state.closingId = null;
    state.closingEditOnly = false;
    renderCalendar();
    renderDayPanel();
    requestAnimationFrame(() => {
      const el = els.taskList.querySelector(".task-item.is-expanded");
      if (el) el.scrollIntoView({ behavior: "smooth", block: "nearest" });
    });
  }

  function openFollowUp(taskId) {
    const target = state.tasks.find((t) => t.id === taskId);
    if (!target) return;
    if (state.selectedDate !== target.date) {
      const dt = parseIsoDate(target.date);
      state.selectedDate = target.date;
      state.viewYear = dt.getFullYear();
      state.viewMonth = dt.getMonth();
      renderCalendar();
    }
    state.expandedId = target.id;
    state.followUpId = target.id;
    state.editingId = null;
    state.movingId = null;
    state.closingId = null;
    state.closingEditOnly = false;
    renderDayPanel();
    requestAnimationFrame(() => {
      const input = document.getElementById("followUpTitle");
      if (input) input.focus();
    });
  }

  function openCloseBox(taskId, editOnly = false) {
    const target = state.tasks.find((t) => t.id === taskId);
    if (!target) return;
    state.expandedId = target.id;
    state.closingId = target.id;
    state.closingEditOnly = Boolean(editOnly);
    state.editingId = null;
    state.movingId = null;
    state.followUpId = null;
    renderDayPanel();
    requestAnimationFrame(() => {
      const input = document.getElementById("closeCommentInput");
      if (input) {
        input.focus();
        const len = input.value.length;
        input.setSelectionRange(len, len);
      }
    });
  }

  function formatDayTitle(str) {
    const dt = parseIsoDate(str);
    const base = `${WEEKDAYS_FULL[dt.getDay()]}, ${dt.getDate()} ${MONTHS_GEN[dt.getMonth()]}`;
    return str === state.today ? `Сегодня · ${dt.getDate()} ${MONTHS_GEN[dt.getMonth()]}` : base;
  }

  function formatShortTime(isoStr) {
    return isoStr && isoStr.length >= 16 ? isoStr.slice(11, 16) : "";
  }

  async function api(url, opts = {}) {
    const res = await fetch(url, {
      headers: { "Content-Type": "application/json" },
      ...opts,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  }

  async function loadAll(preserveSelection = true) {
    const data = await api("/api/data");
    state.today = data.today;
    state.goals = data.goals || {};
    state.reference = data.reference || {};
    state.tasks = data.tasks || [];
    state.stats = data.stats || {};
    state.healthStats = data.health_stats || {};

    if (!preserveSelection || !state.selectedDate) {
      state.selectedDate = state.today;
      const dt = parseIsoDate(state.today);
      state.viewYear = dt.getFullYear();
      state.viewMonth = dt.getMonth();
    }

    populateGoalSelect();
    renderAll();
  }

  function populateGoalSelect() {
    const prev = els.addGoal.value || "G03";
    els.addGoal.innerHTML = "";
    Object.values(state.goals).forEach((g) => {
      const opt = document.createElement("option");
      opt.value = g.id;
      opt.textContent = g.short;
      els.addGoal.appendChild(opt);
    });
    if (state.goals[prev]) els.addGoal.value = prev;
  }

  function renderAll() {
    renderCalendar();
    renderDayPanel();
    renderReviewTab();
  }

  function renderCalendar() {
    els.monthTitle.textContent = `${MONTHS_NOM[state.viewMonth]} ${state.viewYear}`;
    els.calGrid.innerHTML = "";

    const byDate = new Map();
    for (const t of state.tasks) {
      if (!byDate.has(t.date)) byDate.set(t.date, []);
      byDate.get(t.date).push(t);
    }

    const firstDay = new Date(state.viewYear, state.viewMonth, 1);
    const startOffset = (firstDay.getDay() + 6) % 7;
    const gridStart = new Date(state.viewYear, state.viewMonth, 1 - startOffset);

    for (let i = 0; i < 42; i++) {
      const cellDt = new Date(gridStart.getFullYear(), gridStart.getMonth(), gridStart.getDate() + i);
      const iso = toIsoDate(cellDt);
      const dayTasks = byDate.get(iso) || [];
      const total = dayTasks.length;
      const done = dayTasks.filter((t) => t.done).length;
      const hasUrgent = dayTasks.some((t) => !t.done && t.urgent);

      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "cal-cell";
      if (cellDt.getMonth() !== state.viewMonth) btn.classList.add("is-outside");
      if (iso === state.today) btn.classList.add("is-today");
      if (iso === state.selectedDate) btn.classList.add("is-selected");

      const num = document.createElement("span");
      num.className = "cal-day-num";
      num.textContent = String(cellDt.getDate());
      if (hasUrgent) {
        const dot = document.createElement("i");
        dot.className = "urgent-dot";
        num.appendChild(dot);
      }
      btn.appendChild(num);

      const mark = document.createElement("span");
      mark.className = "cal-mark";
      if (total > 0) {
        if (done === total) {
          mark.classList.add("is-done");
          mark.textContent = "✓";
        } else {
          mark.textContent = `${done}/${total}`;
        }
      } else {
        mark.innerHTML = "&nbsp;";
      }
      btn.appendChild(mark);

      btn.addEventListener("click", () => {
        state.selectedDate = iso;
        if (cellDt.getMonth() !== state.viewMonth || cellDt.getFullYear() !== state.viewYear) {
          state.viewYear = cellDt.getFullYear();
          state.viewMonth = cellDt.getMonth();
        }
        state.expandedId = null;
        state.editingId = null;
        state.movingId = null;
        state.followUpId = null;
        state.closingId = null;
        state.closingEditOnly = false;
        renderCalendar();
        renderDayPanel();
        if (window.innerWidth <= 900) {
          els.dayPanel.scrollIntoView({ behavior: "smooth", block: "start" });
        }
      });

      els.calGrid.appendChild(btn);
    }
  }

  function sortTasks(list) {
    const catRank = { critical: 0, sport: 1, bg: 2 };
    return [...list].sort((a, b) => {
      if (Boolean(a.done) !== Boolean(b.done)) return a.done ? 1 : -1;
      if (Boolean(a.urgent) !== Boolean(b.urgent)) return a.urgent ? -1 : 1;
      const ra = catRank[a.category] ?? 9;
      const rb = catRank[b.category] ?? 9;
      if (ra !== rb) return ra - rb;
      return String(a.id).localeCompare(String(b.id));
    });
  }

  function renderDayPanel() {
    const overdueCount = state.stats.overdue_count ?? 0;
    if (overdueCount > 0) {
      els.overdueLine.classList.remove("hidden");
      els.overdueText.textContent = `Просрочено: ${overdueCount}`;
    } else {
      els.overdueLine.classList.add("hidden");
    }

    const dayTasks = sortTasks(state.tasks.filter((t) => t.date === state.selectedDate));
    const total = dayTasks.length;
    const done = dayTasks.filter((t) => t.done).length;

    els.dayTitle.textContent = formatDayTitle(state.selectedDate);
    els.dayCount.textContent = total ? `${done} из ${total}` : "";

    els.taskList.innerHTML = "";
    if (!total) {
      const empty = document.createElement("div");
      empty.className = "empty-day";
      empty.textContent = "На этот день дел нет";
      els.taskList.appendChild(empty);
      return;
    }

    for (const task of dayTasks) {
      els.taskList.appendChild(createTaskItem(task));
    }
  }

  function createTaskItem(task) {
    const isExpanded = state.expandedId === task.id;
    const isFollowUp = state.followUpId === task.id;
    const isClosing = state.closingId === task.id;
    const item = document.createElement("div");
    item.className = "task-item"
      + (task.done ? " is-done" : "")
      + (isExpanded || isFollowUp || isClosing ? " is-expanded" : "");

    const row = document.createElement("div");
    row.className = "task-main";

    const checkBtn = document.createElement("button");
    checkBtn.type = "button";
    checkBtn.className = "task-check";
    checkBtn.textContent = task.done ? "✓" : "";
    checkBtn.title = task.done ? "Снять отметку" : "Выполнено";
    checkBtn.addEventListener("click", async () => {
      if (state.busyIds.has(task.id)) return;
      if (!task.done) {
        if (isClosing) {
          state.closingId = null;
          state.closingEditOnly = false;
          renderDayPanel();
        } else {
          openCloseBox(task.id, false);
        }
        return;
      }
      state.busyIds.add(task.id);
      checkBtn.disabled = true;
      try {
        await api(`/api/tasks/${encodeURIComponent(task.id)}`, {
          method: "PATCH",
          body: JSON.stringify({ done: false }),
        });
        await loadAll(true);
      } catch (err) {
        showToast(`Ошибка: ${err.message}`);
      } finally {
        state.busyIds.delete(task.id);
        checkBtn.disabled = false;
      }
    });

    const textBtn = document.createElement("button");
    textBtn.type = "button";
    textBtn.className = "task-text-btn";
    textBtn.addEventListener("click", () => {
      const closing = isExpanded || isFollowUp || isClosing;
      state.expandedId = closing ? null : task.id;
      state.editingId = null;
      state.movingId = null;
      state.followUpId = null;
      state.closingId = null;
      state.closingEditOnly = false;
      renderDayPanel();
    });

    const titleSpan = document.createElement("span");
    titleSpan.className = "task-title";
    titleSpan.textContent = task.title;
    textBtn.appendChild(titleSpan);

    // At most one quiet hint on the row
    if (task.done && task.completed_at) {
      const h = document.createElement("span");
      h.className = "task-hint is-done-time";
      h.textContent = formatShortTime(task.completed_at);
      textBtn.appendChild(h);
    } else if (task.urgent) {
      const h = document.createElement("span");
      h.className = "task-hint is-urgent";
      h.textContent = "срочно";
      textBtn.appendChild(h);
    } else if (Number(task.moved_count) > 0) {
      const h = document.createElement("span");
      h.className = "task-hint";
      h.textContent = `×${task.moved_count}`;
      textBtn.appendChild(h);
    }

    const quick = document.createElement("div");
    quick.className = "task-quick-actions";

    const btnTomorrow = document.createElement("button");
    btnTomorrow.type = "button";
    btnTomorrow.className = "mini-icon";
    btnTomorrow.textContent = "→";
    btnTomorrow.title = "Перенести на завтра";
    btnTomorrow.addEventListener("click", async () => {
      if (state.busyIds.has(task.id)) return;
      state.busyIds.add(task.id);
      btnTomorrow.disabled = true;
      const nextIso = addDaysIso(task.date, 1);
      try {
        await api(`/api/tasks/${encodeURIComponent(task.id)}`, {
          method: "PATCH",
          body: JSON.stringify({ date: nextIso }),
        });
        showToast("Перенесено на завтра");
        await loadAll(true);
      } catch (err) {
        showToast(`Ошибка: ${err.message}`);
      } finally {
        state.busyIds.delete(task.id);
        btnTomorrow.disabled = false;
      }
    });

    const btnFollowUp = document.createElement("button");
    btnFollowUp.type = "button";
    btnFollowUp.className = "mini-icon";
    btnFollowUp.textContent = "↳";
    btnFollowUp.title = "Создать следующий шаг";
    btnFollowUp.addEventListener("click", () => {
      if (state.followUpId === task.id) {
        state.followUpId = null;
        renderDayPanel();
      } else {
        openFollowUp(task.id);
      }
    });

    const btnMore = document.createElement("button");
    btnMore.type = "button";
    btnMore.className = "mini-icon";
    btnMore.textContent = "⋯";
    btnMore.title = "Детали";
    btnMore.addEventListener("click", () => {
      const closing = isExpanded || isFollowUp || isClosing;
      state.expandedId = closing ? null : task.id;
      state.editingId = null;
      state.movingId = null;
      state.followUpId = null;
      state.closingId = null;
      state.closingEditOnly = false;
      renderDayPanel();
    });

    quick.append(btnTomorrow, btnFollowUp, btnMore);
    row.append(checkBtn, textBtn, quick);
    item.appendChild(row);

    if (state.editingId === task.id) {
      item.appendChild(createEditBox(task));
    } else if (state.closingId === task.id) {
      item.appendChild(createCloseBox(task, state.closingEditOnly));
    } else if (state.followUpId === task.id) {
      item.appendChild(createFollowUpBox(task));
    } else if (isExpanded) {
      item.appendChild(createDetailsBox(task));
    } else if (task.done && task.close_comment) {
      const preview = document.createElement("button");
      preview.type = "button";
      preview.className = "task-close-preview";
      preview.textContent = `✓ ${task.close_comment}`;
      preview.title = "Открыть детали и итог закрытия";
      preview.addEventListener("click", () => {
        state.expandedId = task.id;
        state.editingId = null;
        state.movingId = null;
        state.followUpId = null;
        state.closingId = null;
        state.closingEditOnly = false;
        renderDayPanel();
      });
      item.appendChild(preview);
    }

    return item;
  }

  function createDetailsBox(task) {
    const box = document.createElement("div");
    box.className = "task-details";

    const goal = state.goals[task.goal_id];
    const metaParts = [];
    if (goal) metaParts.push(goal.short);
    if (Number(task.duration_min) > 0) metaParts.push(`~${task.duration_min} мин`);
    if (Number(task.moved_count) > 0) metaParts.push(`перенесено ×${task.moved_count}`);
    if (metaParts.length) {
      const meta = document.createElement("div");
      meta.textContent = metaParts.join(" · ");
      box.appendChild(meta);
    }

    if (task.note) {
      const note = document.createElement("div");
      note.className = "task-note";
      note.textContent = task.note;
      box.appendChild(note);
    }

    if (task.close_comment) {
      const closeNote = document.createElement("div");
      closeNote.className = "task-close-note";

      const closeLabel = document.createElement("div");
      closeLabel.className = "task-close-label";
      const timeLbl = task.completed_at
        ? ` · ${formatShortDate(task.completed_at.slice(0, 10))} ${formatShortTime(task.completed_at)}`.trimEnd()
        : "";
      closeLabel.textContent = `Итог закрытия${timeLbl}`;

      const closeText = document.createElement("div");
      closeText.className = "task-close-text";
      closeText.textContent = task.close_comment;

      closeNote.append(closeLabel, closeText);
      box.appendChild(closeNote);
    }

    const parentTask = task.parent_id
      ? state.tasks.find((t) => t.id === task.parent_id)
      : null;
    const childTasks = state.tasks.filter((t) => t.parent_id === task.id);

    if (parentTask || childTasks.length) {
      const links = document.createElement("div");
      links.className = "task-links";

      if (parentTask) {
        const lrow = document.createElement("div");
        lrow.className = "task-link-row";
        const lbl = document.createElement("span");
        lbl.textContent = "↳ после:";
        const lnk = document.createElement("button");
        lnk.type = "button";
        lnk.className = "task-chain-link";
        lnk.textContent = `${parentTask.title} (${formatShortDate(parentTask.date)})`;
        lnk.addEventListener("click", () => jumpToTask(parentTask.id));
        lrow.append(lbl, lnk);
        links.appendChild(lrow);
      }

      for (const child of childTasks) {
        const lrow = document.createElement("div");
        lrow.className = "task-link-row";
        const lbl = document.createElement("span");
        lbl.textContent = "→ далее:";
        const lnk = document.createElement("button");
        lnk.type = "button";
        lnk.className = "task-chain-link";
        lnk.textContent = `${child.done ? "✓ " : ""}${child.title} (${formatShortDate(child.date)})`;
        lnk.addEventListener("click", () => jumpToTask(child.id));
        lrow.append(lbl, lnk);
        links.appendChild(lrow);
      }

      box.appendChild(links);
    }

    const actions = document.createElement("div");
    actions.className = "task-detail-actions";

    const btnTomorrow = document.createElement("button");
    btnTomorrow.type = "button";
    btnTomorrow.className = "link-btn";
    btnTomorrow.textContent = "На завтра";
    btnTomorrow.addEventListener("click", async () => {
      if (state.busyIds.has(task.id)) return;
      state.busyIds.add(task.id);
      btnTomorrow.disabled = true;
      const nextIso = addDaysIso(task.date, 1);
      try {
        await api(`/api/tasks/${encodeURIComponent(task.id)}`, {
          method: "PATCH",
          body: JSON.stringify({ date: nextIso }),
        });
        showToast("Перенесено на завтра");
        await loadAll(true);
      } catch (err) {
        showToast(`Ошибка: ${err.message}`);
      } finally {
        state.busyIds.delete(task.id);
        btnTomorrow.disabled = false;
      }
    });
    actions.appendChild(btnTomorrow);

    if (state.movingId === task.id) {
      const picker = document.createElement("input");
      picker.type = "date";
      picker.className = "inline-date";
      picker.value = task.date;
      picker.addEventListener("change", async () => {
        if (!picker.value || picker.value === task.date) {
          state.movingId = null;
          renderDayPanel();
          return;
        }
        if (state.busyIds.has(task.id)) return;
        state.busyIds.add(task.id);
        picker.disabled = true;
        try {
          await api(`/api/tasks/${encodeURIComponent(task.id)}`, {
            method: "PATCH",
            body: JSON.stringify({ date: picker.value }),
          });
          state.movingId = null;
          showToast(`Перенесено на ${picker.value}`);
          await loadAll(true);
        } catch (err) {
          showToast(`Ошибка: ${err.message}`);
        } finally {
          state.busyIds.delete(task.id);
          picker.disabled = false;
        }
      });
      actions.appendChild(picker);
    } else {
      const btnDate = document.createElement("button");
      btnDate.type = "button";
      btnDate.className = "link-btn";
      btnDate.textContent = "Другая дата";
      btnDate.addEventListener("click", () => {
        state.movingId = task.id;
        renderDayPanel();
      });
      actions.appendChild(btnDate);
    }

    if (task.done) {
      const btnCloseNote = document.createElement("button");
      btnCloseNote.type = "button";
      btnCloseNote.className = "link-btn";
      btnCloseNote.textContent = task.close_comment ? "Изменить итог" : "Добавить итог";
      btnCloseNote.addEventListener("click", () => openCloseBox(task.id, true));
      actions.appendChild(btnCloseNote);
    }

    const btnFollowUpDetail = document.createElement("button");
    btnFollowUpDetail.type = "button";
    btnFollowUpDetail.className = "link-btn";
    btnFollowUpDetail.textContent = "Следующий шаг";
    btnFollowUpDetail.addEventListener("click", () => openFollowUp(task.id));
    actions.appendChild(btnFollowUpDetail);

    const btnEdit = document.createElement("button");
    btnEdit.type = "button";
    btnEdit.className = "link-btn";
    btnEdit.textContent = "Изменить";
    btnEdit.addEventListener("click", () => {
      state.editingId = task.id;
      state.closingId = null;
      state.closingEditOnly = false;
      renderDayPanel();
    });
    actions.appendChild(btnEdit);

    const btnDel = document.createElement("button");
    btnDel.type = "button";
    btnDel.className = "link-btn is-danger";
    btnDel.textContent = "Удалить";
    btnDel.addEventListener("click", async () => {
      if (state.busyIds.has(task.id)) return;
      if (!confirm(`Удалить «${task.title}»?`)) return;
      state.busyIds.add(task.id);
      btnDel.disabled = true;
      try {
        await api(`/api/tasks/${encodeURIComponent(task.id)}`, { method: "DELETE" });
        showToast("Удалено");
        await loadAll(true);
      } catch (err) {
        showToast(`Ошибка: ${err.message}`);
      } finally {
        state.busyIds.delete(task.id);
        btnDel.disabled = false;
      }
    });
    actions.appendChild(btnDel);

    box.appendChild(actions);
    return box;
  }

  function createCloseBox(task, editOnly = false) {
    const form = document.createElement("form");
    form.className = "close-box";

    const head = document.createElement("div");
    head.className = "close-head";
    head.textContent = editOnly ? "✎ Комментарий к закрытию" : "✓ Закрытие дела";

    const commentIn = document.createElement("textarea");
    commentIn.id = "closeCommentInput";
    commentIn.rows = 2;
    commentIn.placeholder = "Итог / комментарий (необязательно), напр. вес 80.5, талия 90";
    commentIn.value = task.close_comment || "";

    commentIn.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        form.requestSubmit();
      } else if (e.key === "Escape") {
        e.preventDefault();
        state.closingId = null;
        state.closingEditOnly = false;
        renderDayPanel();
      }
    });

    const footer = document.createElement("div");
    footer.className = "close-footer";

    const hint = document.createElement("span");
    hint.className = "close-hint";
    hint.textContent = "Enter — сохранить · Shift+Enter — строка";

    const btns = document.createElement("div");
    btns.className = "followup-btns";

    const btnCancel = document.createElement("button");
    btnCancel.type = "button";
    btnCancel.className = "btn";
    btnCancel.textContent = "Отмена";
    btnCancel.addEventListener("click", () => {
      state.closingId = null;
      state.closingEditOnly = false;
      renderDayPanel();
    });

    const btnSubmit = document.createElement("button");
    btnSubmit.type = "submit";
    btnSubmit.className = "btn btn-ok";
    btnSubmit.textContent = editOnly ? "Сохранить" : "Закрыть";
    btns.append(btnCancel, btnSubmit);

    footer.append(hint, btns);
    form.append(head, commentIn, footer);

    let saving = false;
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (saving || state.busyIds.has(task.id)) return;
      saving = true;
      state.busyIds.add(task.id);
      btnSubmit.disabled = true;
      const comment = commentIn.value.trim();
      const payload = editOnly
        ? { close_comment: comment }
        : { done: true, close_comment: comment };
      try {
        await api(`/api/tasks/${encodeURIComponent(task.id)}`, {
          method: "PATCH",
          body: JSON.stringify(payload),
        });
        state.closingId = null;
        state.closingEditOnly = false;
        state.expandedId = editOnly ? task.id : (comment ? task.id : null);
        await loadAll(true);
        if (editOnly) {
          showToast("Комментарий сохранён");
        } else {
          showToast("Выполнено", {
            actionLabel: "↳ Следующий шаг",
            duration: 5500,
            onAction: () => openFollowUp(task.id),
          });
        }
      } catch (err) {
        showToast(`Ошибка: ${err.message}`);
      } finally {
        saving = false;
        state.busyIds.delete(task.id);
        btnSubmit.disabled = false;
      }
    });

    return form;
  }

  function createFollowUpBox(parentTask) {
    const form = document.createElement("form");
    form.className = "followup-box";

    const head = document.createElement("div");
    head.className = "followup-head";
    const headTitle = document.createElement("span");
    headTitle.textContent = "↳ Следующий шаг";
    head.appendChild(headTitle);
    const goal = state.goals[parentTask.goal_id];
    if (goal) {
      const goalSpan = document.createElement("span");
      goalSpan.className = "followup-goal";
      goalSpan.textContent = goal.short;
      head.appendChild(goalSpan);
    }

    const titleIn = document.createElement("input");
    titleIn.type = "text";
    titleIn.id = "followUpTitle";
    titleIn.placeholder = "Что нужно сделать дальше?";
    titleIn.required = true;

    const baseDate = state.today || parentTask.date;
    const dateRow = document.createElement("div");
    dateRow.className = "followup-date-row";

    const chipsWrap = document.createElement("div");
    chipsWrap.className = "followup-chips";

    const dateIn = document.createElement("input");
    dateIn.type = "date";
    dateIn.className = "inline-date";
    dateIn.required = true;
    dateIn.value = addDaysIso(baseDate, 1);

    const chipPresets = [
      { label: "Завтра", days: 1 },
      { label: "+3 дня", days: 3 },
      { label: "+неделя", days: 7 },
    ];
    const chipButtons = [];
    const syncChips = () => {
      for (const { btn, iso } of chipButtons) {
        btn.classList.toggle("is-active", dateIn.value === iso);
      }
    };

    for (const preset of chipPresets) {
      const iso = addDaysIso(baseDate, preset.days);
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "chip-btn";
      chip.textContent = preset.label;
      chip.addEventListener("click", () => {
        dateIn.value = iso;
        syncChips();
      });
      chipsWrap.appendChild(chip);
      chipButtons.push({ btn: chip, iso });
    }
    syncChips();
    dateIn.addEventListener("input", syncChips);
    dateIn.addEventListener("change", syncChips);

    dateRow.append(chipsWrap, dateIn);

    const noteIn = document.createElement("input");
    noteIn.type = "text";
    noteIn.placeholder = "Заметка (необязательно)";

    const footer = document.createElement("div");
    footer.className = "followup-footer";

    const checks = document.createElement("div");
    checks.className = "followup-checks";

    let closeParentCb = null;
    let parentCloseNoteIn = null;
    if (!parentTask.done) {
      const closeLabel = document.createElement("label");
      closeLabel.className = "inline-check";
      closeParentCb = document.createElement("input");
      closeParentCb.type = "checkbox";
      closeParentCb.checked = true;
      closeLabel.append(closeParentCb, document.createTextNode("Закрыть текущее дело"));
      checks.appendChild(closeLabel);

      parentCloseNoteIn = document.createElement("input");
      parentCloseNoteIn.type = "text";
      parentCloseNoteIn.placeholder = "Итог закрытия текущего дела (необязательно)";
      parentCloseNoteIn.value = parentTask.close_comment || "";
      closeParentCb.addEventListener("change", () => {
        parentCloseNoteIn.classList.toggle("hidden", !closeParentCb.checked);
      });
    }

    const urgLabel = document.createElement("label");
    urgLabel.className = "inline-check";
    const urgCb = document.createElement("input");
    urgCb.type = "checkbox";
    urgCb.checked = false;
    urgLabel.append(urgCb, document.createTextNode("Срочно"));
    checks.appendChild(urgLabel);

    const btns = document.createElement("div");
    btns.className = "followup-btns";
    const btnCancel = document.createElement("button");
    btnCancel.type = "button";
    btnCancel.className = "btn";
    btnCancel.textContent = "Отмена";
    btnCancel.addEventListener("click", () => {
      state.followUpId = null;
      renderDayPanel();
    });

    const btnCreate = document.createElement("button");
    btnCreate.type = "submit";
    btnCreate.className = "btn btn-primary";
    btnCreate.textContent = "Создать";
    btns.append(btnCancel, btnCreate);

    footer.append(checks, btns);
    if (parentCloseNoteIn) {
      form.append(head, titleIn, dateRow, noteIn, parentCloseNoteIn, footer);
    } else {
      form.append(head, titleIn, dateRow, noteIn, footer);
    }

    form.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        e.preventDefault();
        state.followUpId = null;
        renderDayPanel();
      }
    });

    let saving = false;
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (saving) return;
      const title = titleIn.value.trim();
      const targetDate = dateIn.value;
      if (!title || !targetDate) return;

      saving = true;
      btnCreate.disabled = true;
      const goalId = parentTask.goal_id || "G03";
      const category = parentTask.category || deriveCategoryForGoal(goalId);
      try {
        const created = await api("/api/tasks", {
          method: "POST",
          body: JSON.stringify({
            date: targetDate,
            title,
            goal_id: goalId,
            step_id: parentTask.step_id || "",
            category,
            energy: "normal",
            note: noteIn.value.trim(),
            urgent: urgCb.checked,
            parent_id: parentTask.id,
          }),
        });
        if (closeParentCb && closeParentCb.checked && !parentTask.done) {
          const parentPayload = { done: true };
          if (parentCloseNoteIn) {
            parentPayload.close_comment = parentCloseNoteIn.value.trim();
          }
          await api(`/api/tasks/${encodeURIComponent(parentTask.id)}`, {
            method: "PATCH",
            body: JSON.stringify(parentPayload),
          });
        }
        state.followUpId = null;
        state.expandedId = parentTask.id;
        await loadAll(true);
        const createdTask = created && created.task;
        showToast(
          `Создано на ${formatShortDate(targetDate)}`,
          createdTask
            ? {
                actionLabel: "Перейти",
                duration: 5000,
                onAction: () => jumpToTask(createdTask.id),
              }
            : {}
        );
      } catch (err) {
        showToast(`Ошибка: ${err.message}`);
      } finally {
        saving = false;
        btnCreate.disabled = false;
      }
    });

    return form;
  }

  function createEditBox(task) {
    const form = document.createElement("form");
    form.className = "edit-box";

    const titleIn = document.createElement("input");
    titleIn.type = "text";
    titleIn.value = task.title;
    titleIn.required = true;

    const noteIn = document.createElement("input");
    noteIn.type = "text";
    noteIn.value = task.note || "";
    noteIn.placeholder = "Заметка";

    let closeCommentIn = null;
    if (task.done || task.close_comment) {
      closeCommentIn = document.createElement("textarea");
      closeCommentIn.rows = 2;
      closeCommentIn.value = task.close_comment || "";
      closeCommentIn.placeholder = "Комментарий закрытия";
    }

    const row = document.createElement("div");
    row.className = "edit-row";

    const goalSel = document.createElement("select");
    goalSel.style.width = "auto";
    Object.values(state.goals).forEach((g) => {
      const opt = document.createElement("option");
      opt.value = g.id;
      opt.textContent = g.short;
      goalSel.appendChild(opt);
    });
    goalSel.value = task.goal_id || "G03";

    const urgLabel = document.createElement("label");
    urgLabel.className = "inline-check";
    const urgCb = document.createElement("input");
    urgCb.type = "checkbox";
    urgCb.checked = Boolean(task.urgent);
    urgLabel.append(urgCb, document.createTextNode("Срочно"));

    const btns = document.createElement("div");
    btns.style.display = "flex";
    btns.style.gap = "6px";
    const btnCancel = document.createElement("button");
    btnCancel.type = "button";
    btnCancel.className = "btn";
    btnCancel.textContent = "Отмена";
    btnCancel.addEventListener("click", () => {
      state.editingId = null;
      renderDayPanel();
    });

    const btnSave = document.createElement("button");
    btnSave.type = "submit";
    btnSave.className = "btn btn-primary";
    btnSave.textContent = "Сохранить";
    btns.append(btnCancel, btnSave);

    row.append(goalSel, urgLabel, btns);
    if (closeCommentIn) {
      form.append(titleIn, noteIn, closeCommentIn, row);
    } else {
      form.append(titleIn, noteIn, row);
    }

    let saving = false;
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (saving) return;
      saving = true;
      btnSave.disabled = true;
      const patchBody = {
        title: titleIn.value.trim(),
        note: noteIn.value.trim(),
        goal_id: goalSel.value,
        urgent: urgCb.checked,
      };
      if (closeCommentIn) {
        patchBody.close_comment = closeCommentIn.value.trim();
      }
      try {
        await api(`/api/tasks/${encodeURIComponent(task.id)}`, {
          method: "PATCH",
          body: JSON.stringify(patchBody),
        });
        state.editingId = null;
        showToast("Сохранено");
        await loadAll(true);
      } catch (err) {
        showToast(`Ошибка: ${err.message}`);
      } finally {
        saving = false;
        btnSave.disabled = false;
      }
    });

    return form;
  }

  function renderReviewTab() {
    const st = state.stats;
    const hs = state.healthStats || {};
    const strengthDone = Math.max(st.week_sport_strength_done ?? 0, hs.week_strength_done ?? 0);
    const cardioDone = Math.max(st.week_sport_runs_done ?? 0, hs.week_cardio_done ?? 0);
    const foodLabel = hs.last7_logged_days > 0 ? `${hs.last7_avg_kcal} ккал` : "нет логов";
    const protLabel = hs.last7_logged_days > 0 ? `${hs.last7_avg_protein} г` : "—";
    els.reviewMetrics.innerHTML = "";
    const cards = [
      ["Сегодня", `${st.today_done ?? 0}/${st.today_total ?? 0}`],
      ["За 7 дней", `${st.last7_done ?? 0}/${st.last7_planned ?? 0} (${st.last7_rate ?? 0}%)`],
      ["За 14 дней", `${st.last14_done ?? 0}/${st.last14_planned ?? 0} (${st.last14_rate ?? 0}%)`],
      ["Спорт нед.", `сил ${strengthDone}/2 · кардио ${cardioDone}/2`],
      ["Фон нед.", `${st.week_bg_share_pct ?? 0}% (≤20%)`],
      ["Переносы", `${st.total_moved ?? 0}`],
      ["Питание 7д", foodLabel],
      ["Белок 7д", protLabel],
    ];
    for (const [label, val] of cards) {
      const box = document.createElement("div");
      box.className = "metric-box";
      box.innerHTML = `<span class="metric-label">${label}</span><strong class="metric-value">${val}</strong>`;
      els.reviewMetrics.appendChild(box);
    }

    els.goalsProgress.innerHTML = "";
    const byGoal = st.by_goal || {};
    Object.values(state.goals).forEach((g) => {
      const stat = byGoal[g.id];
      if (!stat || stat.total === 0) return;
      const pct = Math.round((stat.done * 100) / stat.total);
      const row = document.createElement("div");
      row.innerHTML = `
        <div class="goal-row-head">
          <span>${g.short}</span>
          <span>${stat.done}/${stat.total}</span>
        </div>
        <div class="goal-track">
          <div class="goal-fill" style="width:${pct}%; background:${g.color};"></div>
        </div>
      `;
      els.goalsProgress.appendChild(row);
    });

    const moved = st.top_moved || [];
    els.movedPanel.classList.toggle("hidden", moved.length === 0);
    els.topMovedList.innerHTML = "";
    for (const m of moved) {
      const row = document.createElement("div");
      row.className = "moved-row";
      const left = document.createElement("span");
      left.textContent = m.title;
      const right = document.createElement("strong");
      right.textContent = `×${m.moved_count}`;
      row.append(left, right);
      els.topMovedList.appendChild(row);
    }

    els.referenceStack.innerHTML = "";
    const refBlocks = [
      ["Финансы — памятка", state.reference.finance || []],
      ["Спорт и питание — памятка", state.reference.fitness || []],
      ["Ритм недели — памятка", state.reference.rhythm || []],
    ];
    for (const [heading, items] of refBlocks) {
      const det = document.createElement("details");
      det.className = "ref-item";
      const sum = document.createElement("summary");
      sum.textContent = heading;
      const ul = document.createElement("ul");
      for (const line of items) {
        const li = document.createElement("li");
        li.textContent = line;
        ul.appendChild(li);
      }
      det.append(sum, ul);
      els.referenceStack.appendChild(det);
    }
  }

  // Events
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.activeTab = btn.dataset.tab;
      document.querySelectorAll(".tab-btn").forEach((b) =>
        b.classList.toggle("is-active", b === btn)
      );
      els.tabCalendar.classList.toggle("hidden", state.activeTab !== "calendar");
      els.tabFood.classList.toggle("hidden", state.activeTab !== "food");
      els.tabSport.classList.toggle("hidden", state.activeTab !== "sport");
      els.tabReview.classList.toggle("hidden", state.activeTab !== "review");
      if (state.activeTab === "review") {
        loadAll(true).catch(() => {});
      }
      window.LifePlanHealth?.onTabActivated?.(state.activeTab);
    });
  });

  els.btnToday.addEventListener("click", () => {
    if (!state.today) return;
    state.selectedDate = state.today;
    const dt = parseIsoDate(state.today);
    state.viewYear = dt.getFullYear();
    state.viewMonth = dt.getMonth();
    state.expandedId = null;
    state.editingId = null;
    state.movingId = null;
    state.followUpId = null;
    state.closingId = null;
    state.closingEditOnly = false;
    renderCalendar();
    renderDayPanel();
    window.LifePlanHealth?.onTodayClicked?.();
  });

  els.btnPrevMonth.addEventListener("click", () => {
    state.viewMonth -= 1;
    if (state.viewMonth < 0) {
      state.viewMonth = 11;
      state.viewYear -= 1;
    }
    renderCalendar();
  });

  els.btnNextMonth.addEventListener("click", () => {
    state.viewMonth += 1;
    if (state.viewMonth > 11) {
      state.viewMonth = 0;
      state.viewYear += 1;
    }
    renderCalendar();
  });

  els.btnAddOpts.addEventListener("click", () => {
    els.addOpts.classList.toggle("hidden");
  });

  els.addTaskForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (state.isSubmittingAdd) return;
    const title = els.addTitle.value.trim();
    if (!title) return;
    const goalId = els.addGoal.value || "G03";
    const category = deriveCategoryForGoal(goalId);
    state.isSubmittingAdd = true;
    els.btnAddSubmit.disabled = true;
    try {
      await api("/api/tasks", {
        method: "POST",
        body: JSON.stringify({
          date: state.selectedDate,
          title,
          goal_id: goalId,
          category,
          energy: "normal",
          note: els.addNote.value.trim(),
          urgent: els.addUrgent.checked,
        }),
      });
      els.addTitle.value = "";
      els.addNote.value = "";
      els.addUrgent.checked = false;
      els.addOpts.classList.add("hidden");
      showToast("Добавлено");
      await loadAll(true);
      els.addTitle.focus();
    } catch (err) {
      showToast(`Ошибка: ${err.message}`);
    } finally {
      state.isSubmittingAdd = false;
      els.btnAddSubmit.disabled = false;
    }
  });

  els.btnCarryOverdue.addEventListener("click", async () => {
    if (state.isCarryingOverdue) return;
    state.isCarryingOverdue = true;
    els.btnCarryOverdue.disabled = true;
    try {
      const res = await api("/api/tasks/carry-overdue", {
        method: "POST",
        body: JSON.stringify({ target_date: state.today }),
      });
      showToast(`Перенесено: ${res.moved}`);
      await loadAll(true);
    } catch (err) {
      showToast(`Ошибка: ${err.message}`);
    } finally {
      state.isCarryingOverdue = false;
      els.btnCarryOverdue.disabled = false;
    }
  });

  els.btnCopySummary.addEventListener("click", async () => {
    try {
      const res = await api("/api/review-summary");
      els.summaryFallback.textContent = res.summary_text;
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(res.summary_text);
        showToast("Сводка скопирована");
      } else {
        els.summaryFallback.classList.remove("hidden");
        showToast("Скопируй текст ниже");
      }
    } catch (err) {
      showToast(`Ошибка: ${err.message}`);
    }
  });

  function applyTheme(mode) {
    document.body.classList.toggle("theme-light", mode === "light");
    els.btnTheme.textContent = mode === "light" ? "☾" : "☀";
  }
  applyTheme(localStorage.getItem("lifePlanTheme") || "dark");
  els.btnTheme.addEventListener("click", () => {
    const next = document.body.classList.contains("theme-light") ? "dark" : "light";
    localStorage.setItem("lifePlanTheme", next);
    applyTheme(next);
  });

  window.LifePlanApp = {
    api,
    showToast,
    getToday: () => state.today,
    reloadCalendar: () => loadAll(true),
    formatShortDate,
    parseIsoDate,
    addDaysIso,
  };

  loadAll(false).catch((err) => showToast(`Ошибка: ${err.message}`));
})();
