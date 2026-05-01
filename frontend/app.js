const state = {
  items: [],
  filtered: [],
  tags: [],
  sources: [],
  statistics: null,
  questionBank: null,
  guideFiltered: [],
  keyword: "",
  searchTimer: null,
  view: "interviews",
};

const els = {
  cards: document.querySelector("#cards"),
  empty: document.querySelector("#emptyState"),
  resultCount: document.querySelector("#resultCount"),
  companyType: document.querySelector("#companyType"),
  position: document.querySelector("#position"),
  difficulty: document.querySelector("#difficulty"),
  sourcePlatform: document.querySelector("#sourcePlatform"),
  tag: document.querySelector("#tag"),
  sort: document.querySelector("#sort"),
  interviewToolbar: document.querySelector("#interviewToolbar"),
  guideToolbar: document.querySelector("#guideToolbar"),
  guideSource: document.querySelector("#guideSource"),
  guideCategory: document.querySelector("#guideCategory"),
  guideDifficulty: document.querySelector("#guideDifficulty"),
  guideTag: document.querySelector("#guideTag"),
  guideView: document.querySelector("#guideView"),
  interviewView: document.querySelector("#interviewView"),
  guideLayout: document.querySelector("#guideLayout"),
  guideCount: document.querySelector("#guideCount"),
  guideEmpty: document.querySelector("#guideEmpty"),
  viewButtons: document.querySelectorAll(".view-switch button"),
  keywordInput: document.querySelector("#keywordInput"),
  statsGrid: document.querySelector("#statsGrid"),
  skillRank: document.querySelector("#skillRank"),
  questionRank: document.querySelector("#questionRank"),
  drawer: document.querySelector("#drawer"),
  drawerMask: document.querySelector("#drawerMask"),
  drawerContent: document.querySelector("#drawerContent"),
  closeDrawer: document.querySelector("#closeDrawer"),
};

function difficultyClass(value) {
  return {
    "简单": "easy",
    "中等": "medium",
    "困难": "hard",
  }[value] || "medium";
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

async function getJson(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`Request failed: ${url}`);
  return response.json();
}

function buildQuery() {
  const params = new URLSearchParams({
    company_type: els.companyType.value,
    position: els.position.value,
    difficulty: els.difficulty.value,
    source_platform: els.sourcePlatform.value,
    tag: els.tag.value,
    keyword: state.keyword,
    sort: els.sort.value,
    page_size: "500",
  });
  return params.toString();
}

async function loadData() {
  const [list, tags, sources, statistics, questionBank] = await Promise.all([
    getJson(`/api/interviews?${buildQuery()}`),
    getJson("/api/tags"),
    getJson("/api/sources"),
    getJson("/api/statistics"),
    getJson("/api/question-bank"),
  ]);

  state.items = list.items;
  state.filtered = list.items;
  state.tags = tags.items;
  state.sources = sources.items;
  state.statistics = statistics;
  state.questionBank = questionBank;
  renderTagOptions();
  renderSourceOptions();
  renderGuideOptions();
  renderCards(list.total);
  renderStatistics();
  renderRanks();
  applyGuideFilter();
}

function renderTagOptions() {
  const current = els.tag.value;
  els.tag.innerHTML = '<option>全部</option>';
  state.tags.forEach((tag) => {
    const option = document.createElement("option");
    option.value = tag.name;
    option.textContent = tag.name;
    els.tag.appendChild(option);
  });
  if ([...els.tag.options].some((option) => option.value === current)) {
    els.tag.value = current;
  }
}

function renderSourceOptions() {
  const current = els.sourcePlatform.value;
  els.sourcePlatform.innerHTML = '<option>全部</option>';
  state.sources.forEach((source) => {
    const option = document.createElement("option");
    option.value = source.name;
    option.textContent = `${source.name} (${source.count})`;
    els.sourcePlatform.appendChild(option);
  });
  if ([...els.sourcePlatform.options].some((option) => option.value === current)) {
    els.sourcePlatform.value = current;
  }
}

function allGuideQuestions() {
  if (!state.questionBank) return [];
  return state.questionBank.categories.flatMap((category) =>
    category.modules.flatMap((module) =>
      module.questions.map((question) => ({
        ...question,
        categoryName: category.name,
        sourceName: category.source,
        moduleName: module.name,
      }))
    )
  );
}

function renderGuideOptions() {
  const questions = allGuideQuestions();
  const sources = [...new Set(questions.map((question) => question.sourceName))].sort();
  const categories = [...new Set(questions.map((question) => question.categoryName))];
  const tags = [...new Set(questions.flatMap((question) => question.tags || []))].sort((a, b) => a.localeCompare(b, "zh-CN"));

  fillSelect(els.guideSource, sources);
  fillSelect(els.guideCategory, categories);
  fillSelect(els.guideTag, tags);
}

function fillSelect(select, values) {
  const current = select.value;
  select.innerHTML = '<option>全部</option>';
  values.forEach((value) => {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = value;
    select.appendChild(option);
  });
  if ([...select.options].some((option) => option.value === current)) {
    select.value = current;
  }
}

function applyGuideFilter() {
  const keyword = state.keyword.trim().toLowerCase();
  const source = els.guideSource.value;
  const category = els.guideCategory.value;
  const difficulty = els.guideDifficulty.value;
  const tag = els.guideTag.value;

  state.guideFiltered = allGuideQuestions().filter((question) => {
    const matchSource = source === "全部" || question.sourceName === source;
    const matchCategory = category === "全部" || question.categoryName === category;
    const matchDifficulty = difficulty === "全部" || question.difficulty === difficulty;
    const matchTag = tag === "全部" || (question.tags || []).includes(tag);
    const haystack = [
      question.question,
      question.categoryName,
      question.moduleName,
      question.source,
      ...(question.tags || []),
    ].join(" ").toLowerCase();
    return matchSource && matchCategory && matchDifficulty && matchTag && (!keyword || haystack.includes(keyword));
  });

  renderGuide();
}

function renderStatistics() {
  const stats = state.statistics || {};
  if (state.view === "guide") {
    const meta = state.questionBank?.meta || {};
    els.statsGrid.innerHTML = [
      ["宝典题目", meta.total_questions || 0, "来自题库文件"],
      ["题库分类", meta.category_count || 0, "Level + 大厂真题"],
      ["模块数量", totalGuideModules(), "按知识方向归档"],
      ["标签数量", totalGuideTags(), "可筛选技术点"],
    ].map(([label, value, hint]) => `
      <article class="stat">
        <span>${label}</span>
        <strong>${value}</strong>
        <em>${hint}</em>
      </article>
    `).join("");
    return;
  }

  const bigFactory = stats.company_type?.["大厂"] || 0;
  const midFactory = stats.company_type?.["中厂"] || 0;
  const llm = stats.position_type?.["大模型"] || 0;
  const hard = stats.difficulty?.["困难"] || 0;

  els.statsGrid.innerHTML = [
    ["总面经", stats.total || 0, "已结构化记录"],
    ["大厂面经", bigFactory, `中厂 ${midFactory} 条`],
    ["大模型方向", llm, "RAG / Agent / 推理"],
    ["困难难度", hard, "高强度技术面"],
  ].map(([label, value, hint]) => `
    <article class="stat">
      <span>${label}</span>
      <strong>${value}</strong>
      <em>${hint}</em>
    </article>
  `).join("");
}

function totalGuideModules() {
  return (state.questionBank?.categories || []).reduce((total, category) => total + category.modules.length, 0);
}

function totalGuideTags() {
  return new Set(allGuideQuestions().flatMap((question) => question.tags || [])).size;
}

function renderGuide() {
  els.guideCount.textContent = `${state.guideFiltered.length} 题`;
  els.guideEmpty.hidden = state.guideFiltered.length > 0;

  if (!state.questionBank) {
    els.guideLayout.innerHTML = "";
    return;
  }

  const visibleIds = new Set(state.guideFiltered.map((question) => `${question.id}-${question.question}`));
  const categories = state.questionBank.categories
    .map((category) => ({
      ...category,
      modules: category.modules
        .map((module) => ({
          ...module,
          questions: module.questions.filter((question) => visibleIds.has(`${question.id}-${question.question}`)),
        }))
        .filter((module) => module.questions.length > 0),
    }))
    .filter((category) => category.modules.length > 0);

  els.guideLayout.innerHTML = categories.map((category) => `
    <section class="guide-category">
      <div class="guide-category-head">
        <div>
          <p>${escapeHtml(category.source)}</p>
          <h3>${escapeHtml(category.name)}</h3>
        </div>
        <span>${category.modules.reduce((sum, module) => sum + module.questions.length, 0)} 题</span>
      </div>
      <div class="guide-modules">
        ${category.modules.map((module) => `
          <details class="guide-module" open>
            <summary>
              <strong>${escapeHtml(module.name)}</strong>
              <span>${module.questions.length} 题</span>
            </summary>
            <div class="guide-questions">
              ${module.questions.map((question) => `
                <article class="guide-question">
                  <div class="guide-question-main">
                    <span class="difficulty ${difficultyClass(question.difficulty)}">${escapeHtml(question.difficulty)}</span>
                    <p>${escapeHtml(question.question)}</p>
                  </div>
                  <div class="guide-question-meta">
                    <span>${escapeHtml(question.source)}</span>
                    ${question.frequency > 1 ? `<span>出现 ${question.frequency} 次</span>` : ""}
                  </div>
                  <div class="tags">
                    ${(question.tags || []).slice(0, 6).map((skill) => `<span>${escapeHtml(skill)}</span>`).join("")}
                  </div>
                </article>
              `).join("")}
            </div>
          </details>
        `).join("")}
      </div>
    </section>
  `).join("");
}

function switchView(view) {
  state.view = view;
  els.viewButtons.forEach((button) => button.classList.toggle("active", button.dataset.view === view));
  els.interviewView.hidden = view !== "interviews";
  els.interviewToolbar.hidden = view !== "interviews";
  els.guideView.hidden = view !== "guide";
  els.guideToolbar.hidden = view !== "guide";
  els.keywordInput.placeholder = view === "guide" ? "搜索题目、分类、标签" : "模糊搜索公司、岗位、问题、技术点";
  renderStatistics();
  if (view === "interviews") {
    loadData().catch((error) => {
      els.cards.innerHTML = `<div class="empty">数据加载失败：${escapeHtml(error.message)}</div>`;
    });
  } else {
    applyGuideFilter();
  }
}

function renderRanks() {
  const stats = state.statistics || {};
  els.skillRank.innerHTML = (stats.top_skills || []).map((item, index) => `
    <button class="rank-item" data-tag="${escapeHtml(item.name)}">
      <span>${index + 1}</span>
      <strong>${escapeHtml(item.name)}</strong>
      <em>${item.count}</em>
    </button>
  `).join("");

  els.questionRank.innerHTML = (stats.top_questions || []).map((item, index) => `
    <div class="question-item">
      <span>${index + 1}</span>
      <p>${escapeHtml(item.question)}</p>
    </div>
  `).join("");

  els.skillRank.querySelectorAll(".rank-item").forEach((button) => {
    button.addEventListener("click", () => {
      els.tag.value = button.dataset.tag;
      loadData();
    });
  });
}

function renderCards(total = state.filtered.length) {
  els.resultCount.textContent = `${total} 条`;
  els.empty.hidden = state.filtered.length > 0;
  els.cards.innerHTML = state.filtered.map((item) => `
    <article class="card" data-id="${escapeHtml(item.id)}">
      <div class="card-head">
        <div>
          <p class="company">${escapeHtml(item.company)} · ${escapeHtml(item.position_type)}</p>
          <h3>${escapeHtml(item.position)}</h3>
        </div>
        <span class="difficulty ${difficultyClass(item.difficulty)}">${escapeHtml(item.difficulty)}</span>
      </div>
      <div class="meta">
        <span>${escapeHtml(item.source_platform)}</span>
        <span>${escapeHtml(item.type)}</span>
        <span>${escapeHtml(item.interview_rounds)}</span>
        <span>${escapeHtml(item.publish_time || "时间未知")}</span>
        <span>${Number(item.likes || 0) + Number(item.collections || 0)} 热度</span>
      </div>
      <p class="summary">${escapeHtml(item.summary)}</p>
      <details class="question-preview">
        <summary>技术问题 ${item.questions.length} 个</summary>
        <ol>
          ${item.questions.slice(0, 5).map((question) => `<li>${escapeHtml(question)}</li>`).join("")}
        </ol>
      </details>
      <div class="tags">
        ${item.skills.map((skill) => `<span>${escapeHtml(skill)}</span>`).join("")}
      </div>
    </article>
  `).join("");

  els.cards.querySelectorAll(".card").forEach((card) => {
    card.addEventListener("click", (event) => {
      if (event.target.closest("details")) return;
      openDrawer(card.dataset.id);
    });
  });
}

async function openDrawer(id) {
  const item = await getJson(`/api/interviews/${encodeURIComponent(id)}`);
  els.drawerContent.innerHTML = `
    <div class="drawer-title">
      <p>${escapeHtml(item.company)} · ${escapeHtml(item.type)}</p>
      <h2>${escapeHtml(item.position)}</h2>
      <div class="meta">
        <span>${escapeHtml(item.source_platform)}</span>
        <span>${escapeHtml(item.company_type)}</span>
        <span>${escapeHtml(item.interview_rounds)}</span>
        <span class="difficulty ${difficultyClass(item.difficulty)}">${escapeHtml(item.difficulty)}</span>
      </div>
    </div>
    <section class="drawer-section">
      <h3>AI总结</h3>
      <p>${escapeHtml(item.summary)}</p>
    </section>
    <section class="drawer-section">
      <h3>面试问题</h3>
      ${item.structured_questions.map((round) => `
        <details open class="round">
          <summary>${escapeHtml(round.round)}</summary>
          <ol>
            ${(round.questions || []).map((question) => `<li>${escapeHtml(question)}</li>`).join("")}
          </ol>
        </details>
      `).join("")}
    </section>
    <section class="drawer-section">
      <h3>技术标签</h3>
      <div class="tags">${item.skills.map((skill) => `<span>${escapeHtml(skill)}</span>`).join("")}</div>
    </section>
    <section class="drawer-section">
      <h3>原始摘要</h3>
      <p>${escapeHtml(item.raw_content)}</p>
    </section>
  `;
  els.drawerMask.hidden = false;
  els.drawer.setAttribute("aria-hidden", "false");
  document.body.classList.add("drawer-open");
}

function closeDrawer() {
  els.drawerMask.hidden = true;
  els.drawer.setAttribute("aria-hidden", "true");
  document.body.classList.remove("drawer-open");
}

["change"].forEach((eventName) => {
  [els.companyType, els.position, els.difficulty, els.sourcePlatform, els.tag, els.sort].forEach((el) => {
    el.addEventListener(eventName, loadData);
  });
});

els.keywordInput.addEventListener("input", (event) => {
  state.keyword = event.target.value;
  window.clearTimeout(state.searchTimer);
  if (state.view === "guide") {
    state.searchTimer = window.setTimeout(applyGuideFilter, 160);
    return;
  }
  state.searchTimer = window.setTimeout(() => {
    loadData().catch((error) => {
      els.cards.innerHTML = `<div class="empty">搜索失败：${escapeHtml(error.message)}</div>`;
    });
  }, 220);
});
els.viewButtons.forEach((button) => {
  button.addEventListener("click", () => switchView(button.dataset.view));
});
[els.guideSource, els.guideCategory, els.guideDifficulty, els.guideTag].forEach((el) => {
  el.addEventListener("change", applyGuideFilter);
});
els.closeDrawer.addEventListener("click", closeDrawer);
els.drawerMask.addEventListener("click", closeDrawer);
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") closeDrawer();
});

loadData().catch((error) => {
  els.cards.innerHTML = `<div class="empty">数据加载失败：${escapeHtml(error.message)}</div>`;
});
