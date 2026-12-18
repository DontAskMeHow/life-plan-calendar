(() => {
  const MONTHS_GEN = [
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
  ];
  const WEEKDAYS_FULL = [
    "Воскресенье", "Понедельник", "Вторник", "Среда",
    "Четверг", "Пятница", "Суббота",
  ];
  const CARDIO_RATES = { run: 10, bike: 6.5, walk: 4.5, other: 6 };
  const CARDIO_LABELS = {
    run: "Бег",
    bike: "Велосипед",
    walk: "Ходьба",
    other: "Кардио",
  };
  const GROUP_LABELS = {
    protein: "Белок",
    carbs: "Гарниры",
    veg: "Овощи/Фрукты",
    extras: "Масла/Прочее",
  };

  const hState = {
    loaded: false,
    today: "",
    foodDate: "",
    foodGroup: "all",
    foodQuery: "",
    selectedFoodId: "",
    sportMode: "strength",
    strengthTemplateId: "",
    cardioKcalTouched: false,
    cardioTitleTouched: false,
    busy: false,
    health: null,
    stats: null,
  };

  const els = {
    foodPrevDay: document.getElementById("foodPrevDay"),
    foodNextDay: document.getElementById("foodNextDay"),
    foodTodayBtn: document.getElementById("foodTodayBtn"),
    foodDateTitle: document.getElementById("foodDateTitle"),
    foodCardioBadge: document.getElementById("foodCardioBadge"),
    foodBars: document.getElementById("foodBars"),
    comboStrip: document.getElementById("comboStrip"),
    foodGroupChips: document.getElementById("foodGroupChips"),
    foodSearch: document.getElementById("foodSearch"),
    foodWeightBox: document.getElementById("foodWeightBox"),
    weightFoodName: document.getElementById("weightFoodName"),
    weightFoodMeta: document.getElementById("weightFoodMeta"),
    foodGramsInput: document.getElementById("foodGramsInput"),
    foodPreview: document.getElementById("foodPreview"),
    btnAddFoodLog: document.getElementById("btnAddFoodLog"),
    foodCatalog: document.getElementById("foodCatalog"),
    customFoodForm: document.getElementById("customFoodForm"),
    customName: document.getElementById("customName"),
    customKcal: document.getElementById("customKcal"),
    customProtein: document.getElementById("customProtein"),
    customFat: document.getElementById("customFat"),
    customCarbs: document.getElementById("customCarbs"),
    customGrams: document.getElementById("customGrams"),
    btnAddCustomLog: document.getElementById("btnAddCustomLog"),
    newCatalogForm: document.getElementById("newCatalogForm"),
    catFoodName: document.getElementById("catFoodName"),
    catFoodGroup: document.getElementById("catFoodGroup"),
    catKcal100: document.getElementById("catKcal100"),
    catProt100: document.getElementById("catProt100"),
    catFat100: document.getElementById("catFat100"),
    catCarb100: document.getElementById("catCarb100"),
    catDefGrams: document.getElementById("catDefGrams"),
    catUnitLabel: document.getElementById("catUnitLabel"),
    btnSaveCatalogFood: document.getElementById("btnSaveCatalogFood"),
    foodLogSummary: document.getElementById("foodLogSummary"),
    foodLogList: document.getElementById("foodLogList"),
    sportSummaryCards: document.getElementById("sportSummaryCards"),
    modeStrengthBtn: document.getElementById("modeStrengthBtn"),
    modeCardioBtn: document.getElementById("modeCardioBtn"),
    strengthForm: document.getElementById("strengthForm"),
    strengthTemplateSelect: document.getElementById("strengthTemplateSelect"),
    workoutDateStrength: document.getElementById("workoutDateStrength"),
    strengthDuration: document.getElementById("strengthDuration"),
    strengthNote: document.getElementById("strengthNote"),
    strengthExercises: document.getElementById("strengthExercises"),
    btnSaveStrength: document.getElementById("btnSaveStrength"),
    cardioForm: document.getElementById("cardioForm"),
    cardioSubtype: document.getElementById("cardioSubtype"),
    workoutDateCardio: document.getElementById("workoutDateCardio"),
    cardioTitle: document.getElementById("cardioTitle"),
    cardioDuration: document.getElementById("cardioDuration"),
    cardioDistance: document.getElementById("cardioDistance"),
    cardioKcal: document.getElementById("cardioKcal"),
    cardioNote: document.getElementById("cardioNote"),
    btnSaveCardio: document.getElementById("btnSaveCardio"),
    measBaselineInfo: document.getElementById("measBaselineInfo"),
    measurementForm: document.getElementById("measurementForm"),
    measDate: document.getElementById("measDate"),
    measWeight: document.getElementById("measWeight"),
    measWaist: document.getElementById("measWaist"),
    measNote: document.getElementById("measNote"),
    btnSaveMeasurement: document.getElementById("btnSaveMeasurement"),
    measurementList: document.getElementById("measurementList"),
    workoutHistory: document.getElementById("workoutHistory"),
  };

  function bridge() {
    return window.LifePlanApp;
  }

  function formatDayTitle(isoStr) {
    if (!isoStr) return "—";
    const dt = bridge().parseIsoDate(isoStr);
    if (isoStr === hState.today) {
      return `Сегодня · ${dt.getDate()} ${MONTHS_GEN[dt.getMonth()]}`;
    }
    return `${WEEKDAYS_FULL[dt.getDay()]}, ${dt.getDate()} ${MONTHS_GEN[dt.getMonth()]}`;
  }

  function makeEl(tag, className, text) {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (text !== undefined && text !== null) el.textContent = String(text);
    return el;
  }

  async function loadHealth(preserveDate = true) {
    const data = await bridge().api("/api/health-data");
    hState.health = data.health;
    hState.stats = data.stats;
    hState.today = data.today;
    hState.loaded = true;
    if (!preserveDate || !hState.foodDate) {
      hState.foodDate = hState.today;
    }
    if (!els.workoutDateStrength.value) els.workoutDateStrength.value = hState.today;
    if (!els.workoutDateCardio.value) els.workoutDateCardio.value = hState.today;
    if (!els.measDate.value) els.measDate.value = hState.today;
    renderFoodTab();
    renderSportTab();
  }

  function computeDayTotals(dateStr) {
    const logs = (hState.health?.food_logs || []).filter((l) => l.date === dateStr);
    const workouts = (hState.health?.workouts || []).filter(
      (w) => w.date === dateStr && w.kind === "cardio"
    );
    const sums = logs.reduce(
      (acc, l) => {
        acc.kcal += Number(l.kcal || 0);
        acc.protein += Number(l.protein || 0);
        acc.fat += Number(l.fat || 0);
        acc.carbs += Number(l.carbs || 0);
        return acc;
      },
      { kcal: 0, protein: 0, fat: 0, carbs: 0 }
    );
    const cardioKcal = workouts.reduce((s, w) => s + Number(w.kcal_burned || 0), 0);
    return {
      logs,
      kcal: Math.round(sums.kcal),
      protein: Math.round(sums.protein * 10) / 10,
      fat: Math.round(sums.fat * 10) / 10,
      carbs: Math.round(sums.carbs * 10) / 10,
      cardioKcal: Math.round(cardioKcal),
    };
  }

  function renderMacroBars(totals) {
    const t = hState.health?.targets || {};
    els.foodBars.innerHTML = "";
    const bars = [
      {
        label: "Калории",
        val: totals.kcal,
        target: t.kcal_max || 1950,
        rangeText: `${t.kcal_min || 1850}–${t.kcal_max || 1950}`,
        unit: "ккал",
        color: totals.kcal > (t.kcal_max || 1950) + totals.cardioKcal ? "var(--warn)" : "var(--accent)",
      },
      {
        label: "Белок",
        val: totals.protein,
        target: t.protein_min || 135,
        rangeText: `${t.protein_min || 135}–${t.protein_max || 150}`,
        unit: "г",
        color: totals.protein >= (t.protein_min || 135) ? "var(--ok)" : "var(--accent)",
      },
      {
        label: "Жиры",
        val: totals.fat,
        target: t.fat_max || 70,
        rangeText: `${t.fat_min || 60}–${t.fat_max || 70}`,
        unit: "г",
        color: totals.fat > (t.fat_max || 70) ? "var(--warn)" : "var(--muted)",
      },
      {
        label: "Углеводы",
        val: totals.carbs,
        target: t.carbs_target || 175,
        rangeText: `~${t.carbs_target || 175}`,
        unit: "г",
        color: "var(--muted)",
      },
    ];

    for (const b of bars) {
      const card = makeEl("div", "macro-bar-card");
      const head = makeEl("div", "macro-bar-head");
      head.appendChild(makeEl("span", "macro-label", b.label));
      head.appendChild(makeEl("strong", "macro-val", `${b.val} / ${b.rangeText} ${b.unit}`));
      const track = makeEl("div", "goal-track");
      const pct = Math.min(100, Math.round((b.val * 100) / Math.max(1, b.target)));
      const fill = makeEl("div", "goal-fill");
      fill.style.width = `${pct}%`;
      fill.style.background = b.color;
      track.appendChild(fill);
      card.append(head, track);
      els.foodBars.appendChild(card);
    }

    if (totals.cardioKcal > 0) {
      els.foodCardioBadge.textContent = `Кардио дня: +${totals.cardioKcal} ккал расхода`;
      els.foodCardioBadge.classList.remove("hidden");
    } else {
      els.foodCardioBadge.classList.add("hidden");
    }
  }

  function renderCombos() {
    els.comboStrip.innerHTML = "";
    const combos = hState.health?.combos || [];
    for (const c of combos) {
      const btn = makeEl("button", "chip-btn combo-btn", `+ ${c.name}`);
      btn.type = "button";
      btn.addEventListener("click", () => submitCombo(c.id, btn));
      els.comboStrip.appendChild(btn);
    }
  }

  function updateWeightPreview() {
    const food = (hState.health?.foods || []).find((f) => f.id === hState.selectedFoodId);
    if (!food) {
      els.foodWeightBox.classList.add("hidden");
      return;
    }
    const grams = Math.max(0, Number(els.foodGramsInput.value || 0));
    const factor = grams / 100;
    const kcal = Math.round(food.kcal_100 * factor);
    const p = Math.round(food.protein_100 * factor * 10) / 10;
    const f = Math.round(food.fat_100 * factor * 10) / 10;
    const c = Math.round(food.carbs_100 * factor * 10) / 10;
    els.foodPreview.textContent = `${kcal} ккал · Б ${p} г · Ж ${f} г · У ${c} г`;
  }

  function selectFoodItem(food) {
    hState.selectedFoodId = food.id;
    els.foodWeightBox.classList.remove("hidden");
    els.weightFoodName.textContent = food.name;
    els.weightFoodMeta.textContent = `${food.kcal_100} ккал / 100 г · Б ${food.protein_100}`;
    els.foodGramsInput.value = String(food.default_grams);
    updateWeightPreview();
    renderCatalog();
    els.foodGramsInput.focus();
    els.foodGramsInput.select();
  }

  function renderCatalog() {
    els.foodCatalog.innerHTML = "";
    const query = hState.foodQuery.trim().toLowerCase();
    const foods = (hState.health?.foods || []).filter((f) => {
      if (hState.foodGroup !== "all" && f.group !== hState.foodGroup) return false;
      if (query && !f.name.toLowerCase().includes(query)) return false;
      return true;
    });

    if (foods.length === 0) {
      els.foodCatalog.appendChild(makeEl("div", "empty-day", "Ничего не найдено"));
      return;
    }

    for (const food of foods) {
      const card = makeEl(
        "div",
        `food-card${food.id === hState.selectedFoodId ? " is-selected" : ""}`
      );
      const mainBtn = makeEl("button", "food-card-main");
      mainBtn.type = "button";
      const top = makeEl("div", "food-card-top");
      top.appendChild(makeEl("span", "food-card-name", food.name));
      top.appendChild(
        makeEl("span", "food-card-meta", `${food.default_grams} г (${food.unit_label})`)
      );
      const sub = makeEl(
        "div",
        "food-card-sub",
        `${GROUP_LABELS[food.group] || food.group} · ${food.kcal_100} ккал / 100 г · Б ${food.protein_100}`
      );
      mainBtn.append(top, sub);
      mainBtn.addEventListener("click", () => selectFoodItem(food));
      card.appendChild(mainBtn);

      if (food.custom) {
        const delBtn = makeEl("button", "mini-icon food-card-del", "×");
        delBtn.type = "button";
        delBtn.title = "Удалить продукт из справочника";
        delBtn.addEventListener("click", (e) => {
          e.stopPropagation();
          deleteCatalogFood(food.id, delBtn);
        });
        card.appendChild(delBtn);
      }
      els.foodCatalog.appendChild(card);
    }
  }

  function renderFoodLogs(totals) {
    els.foodLogSummary.textContent = `${totals.kcal} ккал · Б ${totals.protein} г`;
    els.foodLogList.innerHTML = "";
    if (totals.logs.length === 0) {
      els.foodLogList.appendChild(
        makeEl("div", "empty-day", "За этот день ещё ничего не записано")
      );
      return;
    }

    const ordered = [...totals.logs].reverse();
    for (const log of ordered) {
      const row = makeEl("div", "food-log-row");
      const info = makeEl("div", "food-log-info");
      const titleLine = makeEl("div", "food-log-name", `${log.name} · ${log.grams} г`);
      const macros = makeEl(
        "div",
        "food-log-macros",
        `${log.kcal} ккал · Б ${log.protein} · Ж ${log.fat} · У ${log.carbs}`
      );
      info.append(titleLine, macros);

      const delBtn = makeEl("button", "mini-icon", "×");
      delBtn.type = "button";
      delBtn.title = "Удалить запись";
      delBtn.addEventListener("click", () => deleteFoodLog(log.id, delBtn));
      row.append(info, delBtn);
      els.foodLogList.appendChild(row);
    }
  }

  function renderFoodTab() {
    if (!hState.loaded) return;
    els.foodDateTitle.textContent = formatDayTitle(hState.foodDate);
    const totals = computeDayTotals(hState.foodDate);
    renderMacroBars(totals);
    renderCombos();
    renderCatalog();
    renderFoodLogs(totals);
    updateWeightPreview();
  }

  function populateStrengthTemplates() {
    const templates = hState.health?.workout_templates || [];
    const prev = els.strengthTemplateSelect.value;
    els.strengthTemplateSelect.innerHTML = "";
    for (const tpl of templates) {
      const opt = makeEl("option", "", tpl.name);
      opt.value = tpl.id;
      els.strengthTemplateSelect.appendChild(opt);
    }
    if (prev && templates.some((t) => t.id === prev)) {
      els.strengthTemplateSelect.value = prev;
    }
    const activeId = els.strengthTemplateSelect.value;
    if (activeId !== hState.strengthTemplateId || els.strengthExercises.children.length === 0) {
      renderStrengthExercises();
    }
  }

  function renderStrengthExercises() {
    const templates = hState.health?.workout_templates || [];
    const tpl = templates.find((t) => t.id === els.strengthTemplateSelect.value) || templates[0];
    els.strengthExercises.innerHTML = "";
    if (!tpl) return;
    hState.strengthTemplateId = tpl.id;
    els.strengthDuration.value = String(tpl.duration_min || 40);
    const prevResults = hState.stats?.last_exercise_results || {};

    for (const ex of tpl.exercises || []) {
      const row = makeEl("div", "exercise-row");
      const label = makeEl("div", "exercise-head");
      label.appendChild(makeEl("strong", "", ex.name));
      const prevVal = prevResults[ex.name];
      const hintText = prevVal
        ? `План: ${ex.target} · прошлый раз: ${prevVal}`
        : `План: ${ex.target}`;
      label.appendChild(makeEl("span", "muted-text", hintText));

      const input = makeEl("input", "exercise-actual-input");
      input.type = "text";
      input.dataset.exName = ex.name;
      input.dataset.exTarget = ex.target;
      input.placeholder = prevVal || ex.target;
      input.value = prevVal || ex.target;

      row.append(label, input);
      els.strengthExercises.appendChild(row);
    }
  }

  function updateCardioAutoFields() {
    const sub = els.cardioSubtype.value || "run";
    const mins = Math.max(1, Number(els.cardioDuration.value || 40));
    if (!hState.cardioKcalTouched) {
      const rate = CARDIO_RATES[sub] || 6;
      els.cardioKcal.value = String(Math.round(mins * rate));
    }
    if (!hState.cardioTitleTouched) {
      const dist = els.cardioDistance.value.trim();
      const distPart = dist ? ` ${dist} км` : ` ${mins} мин`;
      els.cardioTitle.value = `${CARDIO_LABELS[sub] || "Кардио"}${distPart}`;
    }
  }

  function renderSportSummary() {
    const st = hState.stats || {};
    const t = hState.health?.targets || {};
    els.sportSummaryCards.innerHTML = "";
    const latest = st.latest_measurement;
    const measVal = latest
      ? `${latest.weight_kg} кг${latest.waist_cm ? ` / ${latest.waist_cm} см` : ""}`
      : "—";
    const deltaVal =
      st.weight_delta_kg !== null && st.weight_delta_kg !== undefined
        ? `${st.weight_delta_kg > 0 ? "+" : ""}${st.weight_delta_kg} кг`
        : "старт";

    const cards = [
      ["Силовые нед.", `${st.week_strength_done ?? 0}/${t.weekly_strength || 2}`],
      ["Кардио нед.", `${st.week_cardio_done ?? 0}/${t.weekly_cardio || 2} · ${st.week_cardio_kcal ?? 0} ккал`],
      ["Последний замер", `${measVal} (${deltaVal})`],
    ];
    for (const [label, val] of cards) {
      const box = makeEl("div", "metric-box");
      box.append(makeEl("span", "metric-label", label), makeEl("strong", "metric-value", val));
      els.sportSummaryCards.appendChild(box);
    }
  }

  function renderMeasurements() {
    const st = hState.stats || {};
    const base = st.baseline_measurement;
    els.measBaselineInfo.textContent = base
      ? `База (${bridge().formatShortDate(base.date)}): ${base.weight_kg} кг / ${base.waist_cm ?? "—"} см`
      : "";
    els.measurementList.innerHTML = "";
    const list = hState.health?.measurements || [];
    if (list.length === 0) {
      els.measurementList.appendChild(makeEl("div", "empty-day", "Замеров пока нет"));
      return;
    }

    for (const m of list) {
      const row = makeEl("div", "food-log-row");
      const info = makeEl("div", "food-log-info");
      const waistPart = m.waist_cm ? ` · талия ${m.waist_cm} см` : "";
      const head = makeEl(
        "div",
        "food-log-name",
        `${bridge().formatShortDate(m.date)} · ${m.weight_kg} кг${waistPart}`
      );
      info.appendChild(head);
      if (m.note) {
        info.appendChild(makeEl("div", "food-log-macros", m.note));
      }
      const delBtn = makeEl("button", "mini-icon", "×");
      delBtn.type = "button";
      delBtn.title = "Удалить замер";
      delBtn.addEventListener("click", () => deleteMeasurement(m.id, delBtn));
      row.append(info, delBtn);
      els.measurementList.appendChild(row);
    }
  }

  function renderWorkoutHistory() {
    els.workoutHistory.innerHTML = "";
    const list = hState.health?.workouts || [];
    if (list.length === 0) {
      els.workoutHistory.appendChild(makeEl("div", "empty-day", "Тренировок пока нет"));
      return;
    }

    for (const w of list.slice(0, 20)) {
      const row = makeEl("div", "workout-row");
      const top = makeEl("div", "workout-row-top");
      const badgeText = w.kind === "strength" ? "Силовая" : CARDIO_LABELS[w.subtype] || "Кардио";
      const left = makeEl("div", "workout-row-title-wrap");
      left.appendChild(makeEl("span", `badge badge-${w.kind}`, badgeText));
      left.appendChild(
        makeEl("strong", "", `${bridge().formatShortDate(w.date)} · ${w.title}`)
      );

      const delBtn = makeEl("button", "mini-icon", "×");
      delBtn.type = "button";
      delBtn.title = "Удалить тренировку";
      delBtn.addEventListener("click", () => deleteWorkout(w.id, delBtn));
      top.append(left, delBtn);

      const distPart = w.distance_km ? ` · ${w.distance_km} км` : "";
      const meta = makeEl(
        "div",
        "food-log-macros",
        `${w.duration_min} мин${distPart} · ~${w.kcal_burned} ккал${w.note ? ` · ${w.note}` : ""}`
      );
      row.append(top, meta);

      if (w.exercises && w.exercises.length > 0) {
        const exText = w.exercises.map((e) => `${e.name}: ${e.actual}`).join(" · ");
        row.appendChild(makeEl("div", "workout-ex-summary", exText));
      }
      els.workoutHistory.appendChild(row);
    }
  }

  function renderSportTab() {
    if (!hState.loaded) return;
    renderSportSummary();
    populateStrengthTemplates();
    updateCardioAutoFields();
    renderMeasurements();
    renderWorkoutHistory();
  }

  async function submitCombo(comboId, btn) {
    if (hState.busy) return;
    hState.busy = true;
    btn.disabled = true;
    try {
      await bridge().api("/api/food-logs", {
        method: "POST",
        body: JSON.stringify({ date: hState.foodDate, combo_id: comboId }),
      });
      bridge().showToast("Комбо добавлено");
      await loadHealth(true);
      await bridge().reloadCalendar();
    } catch (err) {
      bridge().showToast(`Ошибка: ${err.message}`);
    } finally {
      hState.busy = false;
      btn.disabled = false;
    }
  }

  async function deleteFoodLog(logId, btn) {
    if (hState.busy) return;
    hState.busy = true;
    if (btn) btn.disabled = true;
    try {
      await bridge().api(`/api/food-logs/${encodeURIComponent(logId)}`, {
        method: "DELETE",
      });
      await loadHealth(true);
      await bridge().reloadCalendar();
    } catch (err) {
      bridge().showToast(`Ошибка: ${err.message}`);
    } finally {
      hState.busy = false;
      if (btn) btn.disabled = false;
    }
  }

  async function deleteCatalogFood(foodId, btn) {
    if (hState.busy) return;
    hState.busy = true;
    if (btn) btn.disabled = true;
    try {
      await bridge().api(`/api/foods/${encodeURIComponent(foodId)}`, {
        method: "DELETE",
      });
      if (hState.selectedFoodId === foodId) hState.selectedFoodId = "";
      bridge().showToast("Продукт удалён");
      await loadHealth(true);
    } catch (err) {
      bridge().showToast(`Ошибка: ${err.message}`);
    } finally {
      hState.busy = false;
      if (btn) btn.disabled = false;
    }
  }

  async function deleteWorkout(workoutId, btn) {
    if (hState.busy) return;
    hState.busy = true;
    if (btn) btn.disabled = true;
    try {
      await bridge().api(`/api/workouts/${encodeURIComponent(workoutId)}`, {
        method: "DELETE",
      });
      await loadHealth(true);
      await bridge().reloadCalendar();
    } catch (err) {
      bridge().showToast(`Ошибка: ${err.message}`);
    } finally {
      hState.busy = false;
      if (btn) btn.disabled = false;
    }
  }

  async function deleteMeasurement(measId, btn) {
    if (hState.busy) return;
    hState.busy = true;
    if (btn) btn.disabled = true;
    try {
      await bridge().api(`/api/measurements/${encodeURIComponent(measId)}`, {
        method: "DELETE",
      });
      await loadHealth(true);
      await bridge().reloadCalendar();
    } catch (err) {
      bridge().showToast(`Ошибка: ${err.message}`);
    } finally {
      hState.busy = false;
      if (btn) btn.disabled = false;
    }
  }

  // Events
  els.foodPrevDay.addEventListener("click", () => {
    if (!hState.foodDate) return;
    hState.foodDate = bridge().addDaysIso(hState.foodDate, -1);
    renderFoodTab();
  });

  els.foodNextDay.addEventListener("click", () => {
    if (!hState.foodDate) return;
    hState.foodDate = bridge().addDaysIso(hState.foodDate, 1);
    renderFoodTab();
  });

  els.foodTodayBtn.addEventListener("click", () => {
    if (!hState.today) return;
    hState.foodDate = hState.today;
    renderFoodTab();
  });

  els.foodGroupChips.querySelectorAll(".chip-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      hState.foodGroup = btn.dataset.group || "all";
      els.foodGroupChips.querySelectorAll(".chip-btn").forEach((b) =>
        b.classList.toggle("is-active", b === btn)
      );
      renderCatalog();
    });
  });

  els.foodSearch.addEventListener("input", () => {
    hState.foodQuery = els.foodSearch.value;
    renderCatalog();
  });

  els.foodGramsInput.addEventListener("input", updateWeightPreview);

  els.foodWeightBox.querySelectorAll("[data-mult]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const food = (hState.health?.foods || []).find((f) => f.id === hState.selectedFoodId);
      if (!food) return;
      const mult = Number(btn.dataset.mult || 1);
      els.foodGramsInput.value = String(Math.max(1, Math.round(food.default_grams * mult)));
      updateWeightPreview();
    });
  });

  els.foodWeightBox.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (hState.busy || !hState.selectedFoodId) return;
    hState.busy = true;
    els.btnAddFoodLog.disabled = true;
    try {
      await bridge().api("/api/food-logs", {
        method: "POST",
        body: JSON.stringify({
          date: hState.foodDate,
          food_id: hState.selectedFoodId,
          grams: Number(els.foodGramsInput.value),
        }),
      });
      bridge().showToast("Добавлено в день");
      await loadHealth(true);
      await bridge().reloadCalendar();
    } catch (err) {
      bridge().showToast(`Ошибка: ${err.message}`);
    } finally {
      hState.busy = false;
      els.btnAddFoodLog.disabled = false;
    }
  });

  els.customFoodForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (hState.busy) return;
    hState.busy = true;
    els.btnAddCustomLog.disabled = true;
    try {
      await bridge().api("/api/food-logs", {
        method: "POST",
        body: JSON.stringify({
          date: hState.foodDate,
          name: els.customName.value.trim(),
          kcal: Number(els.customKcal.value),
          protein: Number(els.customProtein.value || 0),
          fat: Number(els.customFat.value || 0),
          carbs: Number(els.customCarbs.value || 0),
          grams: els.customGrams.value ? Number(els.customGrams.value) : 100,
        }),
      });
      els.customFoodForm.reset();
      bridge().showToast("Блюдо записано");
      await loadHealth(true);
      await bridge().reloadCalendar();
    } catch (err) {
      bridge().showToast(`Ошибка: ${err.message}`);
    } finally {
      hState.busy = false;
      els.btnAddCustomLog.disabled = false;
    }
  });

  els.newCatalogForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (hState.busy) return;
    hState.busy = true;
    els.btnSaveCatalogFood.disabled = true;
    try {
      await bridge().api("/api/foods", {
        method: "POST",
        body: JSON.stringify({
          name: els.catFoodName.value.trim(),
          group: els.catFoodGroup.value,
          kcal_100: Number(els.catKcal100.value),
          protein_100: Number(els.catProt100.value || 0),
          fat_100: Number(els.catFat100.value || 0),
          carbs_100: Number(els.catCarb100.value || 0),
          default_grams: Number(els.catDefGrams.value || 100),
          unit_label: els.catUnitLabel.value.trim() || "г",
        }),
      });
      els.newCatalogForm.reset();
      bridge().showToast("Продукт сохранён в справочник");
      await loadHealth(true);
    } catch (err) {
      bridge().showToast(`Ошибка: ${err.message}`);
    } finally {
      hState.busy = false;
      els.btnSaveCatalogFood.disabled = false;
    }
  });

  [els.modeStrengthBtn, els.modeCardioBtn].forEach((btn) => {
    btn.addEventListener("click", () => {
      hState.sportMode = btn.dataset.sportMode || "strength";
      els.modeStrengthBtn.classList.toggle("is-active", hState.sportMode === "strength");
      els.modeCardioBtn.classList.toggle("is-active", hState.sportMode === "cardio");
      els.strengthForm.classList.toggle("hidden", hState.sportMode !== "strength");
      els.cardioForm.classList.toggle("hidden", hState.sportMode !== "cardio");
    });
  });

  els.strengthTemplateSelect.addEventListener("change", renderStrengthExercises);

  els.strengthForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (hState.busy) return;
    const templates = hState.health?.workout_templates || [];
    const tpl = templates.find((t) => t.id === els.strengthTemplateSelect.value);
    const exercises = [];
    els.strengthExercises.querySelectorAll(".exercise-actual-input").forEach((inp) => {
      const actual = inp.value.trim();
      if (actual) {
        exercises.push({
          name: inp.dataset.exName,
          target: inp.dataset.exTarget,
          actual,
        });
      }
    });

    hState.busy = true;
    els.btnSaveStrength.disabled = true;
    try {
      await bridge().api("/api/workouts", {
        method: "POST",
        body: JSON.stringify({
          kind: "strength",
          template_id: tpl ? tpl.id : "",
          title: tpl ? tpl.name : "Силовая тренировка",
          date: els.workoutDateStrength.value || hState.today,
          duration_min: Number(els.strengthDuration.value || 40),
          note: els.strengthNote.value.trim(),
          exercises,
        }),
      });
      els.strengthNote.value = "";
      hState.strengthTemplateId = "";
      bridge().showToast("Силовая записана");
      await loadHealth(true);
      await bridge().reloadCalendar();
    } catch (err) {
      bridge().showToast(`Ошибка: ${err.message}`);
    } finally {
      hState.busy = false;
      els.btnSaveStrength.disabled = false;
    }
  });

  els.cardioSubtype.addEventListener("change", () => {
    hState.cardioKcalTouched = false;
    hState.cardioTitleTouched = false;
    updateCardioAutoFields();
  });

  els.cardioDuration.addEventListener("input", updateCardioAutoFields);
  els.cardioDistance.addEventListener("input", updateCardioAutoFields);
  els.cardioKcal.addEventListener("input", () => {
    hState.cardioKcalTouched = els.cardioKcal.value.trim() !== "";
  });
  els.cardioTitle.addEventListener("input", () => {
    hState.cardioTitleTouched = els.cardioTitle.value.trim() !== "";
  });

  els.cardioForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (hState.busy) return;
    hState.busy = true;
    els.btnSaveCardio.disabled = true;
    try {
      await bridge().api("/api/workouts", {
        method: "POST",
        body: JSON.stringify({
          kind: "cardio",
          subtype: els.cardioSubtype.value,
          title: els.cardioTitle.value.trim(),
          date: els.workoutDateCardio.value || hState.today,
          duration_min: Number(els.cardioDuration.value || 40),
          distance_km: els.cardioDistance.value ? Number(els.cardioDistance.value) : null,
          kcal_burned: els.cardioKcal.value ? Number(els.cardioKcal.value) : null,
          note: els.cardioNote.value.trim(),
        }),
      });
      els.cardioNote.value = "";
      hState.cardioKcalTouched = false;
      hState.cardioTitleTouched = false;
      bridge().showToast("Кардио записано");
      await loadHealth(true);
      await bridge().reloadCalendar();
    } catch (err) {
      bridge().showToast(`Ошибка: ${err.message}`);
    } finally {
      hState.busy = false;
      els.btnSaveCardio.disabled = false;
    }
  });

  els.measurementForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (hState.busy) return;
    hState.busy = true;
    els.btnSaveMeasurement.disabled = true;
    try {
      await bridge().api("/api/measurements", {
        method: "POST",
        body: JSON.stringify({
          date: els.measDate.value || hState.today,
          weight_kg: Number(els.measWeight.value),
          waist_cm: els.measWaist.value ? Number(els.measWaist.value) : null,
          note: els.measNote.value.trim(),
        }),
      });
      els.measWeight.value = "";
      els.measWaist.value = "";
      els.measNote.value = "";
      bridge().showToast("Замер сохранён");
      await loadHealth(true);
      await bridge().reloadCalendar();
    } catch (err) {
      bridge().showToast(`Ошибка: ${err.message}`);
    } finally {
      hState.busy = false;
      els.btnSaveMeasurement.disabled = false;
    }
  });

  window.LifePlanHealth = {
    onTabActivated(tab) {
      if (tab === "food" || tab === "sport") {
        loadHealth(true).catch((err) => bridge().showToast(`Ошибка: ${err.message}`));
      }
    },
    onTodayClicked() {
      if (!hState.today) return;
      hState.foodDate = hState.today;
      renderFoodTab();
    },
  };

  loadHealth(false).catch(() => {});
})();
