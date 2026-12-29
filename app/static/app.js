(() => {
  let accounts = [];
  let awsRegions = [];
  let sendLogs = [];

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function showToast(msg) {
    const container = $("#toast-container");
    const el = document.createElement("div");
    el.className = "toast";
    el.textContent = msg;
    container.appendChild(el);
    setTimeout(() => el.remove(), 3200);
  }

  async function apiFetch(url, options = {}) {
    const res = await fetch(url, options);
    if (res.status === 401) {
      window.location.href = "/login";
      throw new Error("登入已過期，正在跳轉至登入頁...");
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.detail || `HTTP ${res.status}`);
    }
    return data;
  }

  // ==================== NAVIGATION ====================
  function switchTab(tabName, pushUrl = true) {
    $$(".nav-tab").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tab === tabName);
    });
    $$(".tab-panel").forEach((panel) => {
      panel.classList.toggle("active", panel.id === `tab-${tabName}`);
    });
    if (pushUrl) {
      const targetPath = tabName === "accounts" ? "/accounts" : `/${tabName}`;
      if (window.location.pathname !== targetPath) {
        window.history.pushState({ tab: tabName }, "", targetPath);
      }
    }
    if (tabName === "logs") {
      loadLogs();
    }
  }

  window.addEventListener("popstate", () => {
    const p = window.location.pathname.replace(/^\//, "");
    switchTab(["accounts", "send", "logs"].includes(p) ? p : "accounts", false);
  });

  // ==================== REGIONS & ACCOUNTS ====================
  async function loadAwsRegions() {
    const data = await apiFetch("/api/aws-regions");
    awsRegions = data.regions || [];
    const sel = $("#acc-region");
    sel.innerHTML = `<option value="">-- 自訂 SMTP 主機 --</option>` +
      awsRegions
        .map(
          (r) =>
            `<option value="${escapeHtml(r.region)}" data-host="${escapeHtml(r.host)}">${escapeHtml(r.region)} — ${escapeHtml(r.name)}</option>`
        )
        .join("");
  }

  async function loadAccounts() {
    const data = await apiFetch("/api/accounts");
    accounts = data.accounts || [];
    $("#nav-account-count").textContent = accounts.length;
    renderAccountsGrid();
    populateSendAccountSelect();
  }

  function statusBadgeHtml(status) {
    if (status === "SUCCESS") return `<span class="badge badge-ok">連線正常</span>`;
    if (status === "FAILED") return `<span class="badge badge-fail">連線失敗</span>`;
    return `<span class="badge badge-untested">尚未測試</span>`;
  }

  function renderAccountsGrid() {
    const grid = $("#accounts-grid");
    const empty = $("#accounts-empty");
    if (!accounts.length) {
      grid.innerHTML = "";
      empty.classList.remove("hidden");
      return;
    }
    empty.classList.add("hidden");

    grid.innerHTML = accounts
      .map((acc) => {
        const matchedRegion = awsRegions.find((r) => r.region === acc.aws_region);
        const regionLabel = matchedRegion && matchedRegion.zh_name
          ? `${acc.aws_region} ${matchedRegion.zh_name}`
          : acc.aws_region;
        const regionBadge = acc.aws_region
          ? `<span class="badge badge-region">${escapeHtml(regionLabel)}</span>`
          : "";
        const notesHtml = acc.notes
          ? `<p class="acc-notes">備註：${escapeHtml(acc.notes)}</p>`
          : "";
        const lastTestInfo = acc.last_test_at
          ? `最後測試：${escapeHtml(acc.last_test_at)}`
          : "尚未執行連線驗證";

        return `
          <div class="account-card" data-id="${acc.id}">
            <div class="acc-card-top">
              <div>
                <h3 class="acc-title">${escapeHtml(acc.name)}</h3>
              </div>
              <div class="badges">
                ${regionBadge}
                <span class="badge badge-enc">${escapeHtml(acc.encryption)} : ${acc.port}</span>
                ${statusBadgeHtml(acc.last_test_status)}
              </div>
            </div>

            <div class="acc-details">
              <div class="acc-detail-row">
                <span>SMTP 主機</span>
                <code>${escapeHtml(acc.host)}:${acc.port}</code>
              </div>
              <div class="acc-detail-row">
                <span>SMTP 帳號</span>
                <code>${escapeHtml(acc.username || "(無認證)")}</code>
              </div>
              <div class="acc-detail-row">
                <span>SMTP 密碼</span>
                <code>${escapeHtml(acc.password_masked || "(空)")}</code>
              </div>
              <div class="acc-detail-row">
                <span>預設寄件者</span>
                <code>${escapeHtml(acc.from_name ? `${acc.from_name} <${acc.from_email}>` : acc.from_email)}</code>
              </div>
              ${
                acc.config_set
                  ? `<div class="acc-detail-row"><span>Config Set</span><code>${escapeHtml(acc.config_set)}</code></div>`
                  : ""
              }
            </div>

            ${notesHtml}

            <div class="acc-status-line">
              <span>${lastTestInfo}</span>
            </div>

            <div class="acc-actions">
              <button class="btn btn-primary btn-sm act-use-send" data-id="${acc.id}" type="button">去發測試信</button>
              <button class="btn btn-outline btn-sm act-test-conn" data-id="${acc.id}" type="button">測試連線</button>
              <button class="btn btn-outline btn-sm act-edit" data-id="${acc.id}" type="button">編輯</button>
              <button class="btn btn-outline btn-sm act-clone" data-id="${acc.id}" type="button">複製</button>
              <button class="btn btn-danger-outline btn-sm act-delete" data-id="${acc.id}" type="button">刪除</button>
            </div>
          </div>
        `;
      })
      .join("");
  }

  function populateSendAccountSelect(selectedId = null) {
    const sel = $("#send-account-id");
    const prevVal = selectedId || sel.value;
    if (!accounts.length) {
      sel.innerHTML = `<option value="">-- 請先至「SMTP 帳號管理」新增帳號 --</option>`;
      return;
    }
    sel.innerHTML = accounts
      .map(
        (a) =>
          `<option value="${a.id}">${escapeHtml(a.name)} (${escapeHtml(a.host)}:${a.port})</option>`
      )
      .join("");

    if (prevVal && accounts.some((a) => String(a.id) === String(prevVal))) {
      sel.value = String(prevVal);
    } else {
      sel.value = String(accounts[0].id);
    }
    syncSenderFromSelectedAccount();
  }

  function syncSenderFromSelectedAccount() {
    const accId = Number($("#send-account-id").value);
    const acc = accounts.find((a) => a.id === accId);
    if (!acc) return;
    $("#send-from-email").value = acc.from_email || "";
    $("#send-from-name").value = acc.from_name || "";
    $("#send-config-set").value = acc.config_set || "";
  }

  // ==================== ACCOUNT MODAL ====================
  function openAccountModal(mode, acc = null) {
    $("#modal-test-result").classList.add("hidden");
    $("#modal-test-result").innerHTML = "";
    $("#acc-password").type = "password";
    $("#btn-toggle-pwd").textContent = "顯示";

    if (mode === "edit" && acc) {
      $("#modal-title").textContent = `編輯 SMTP 帳號 — ${acc.name}`;
      $("#acc-id").value = acc.id;
      $("#acc-name").value = acc.name;
      $("#acc-region").value = acc.aws_region || "";
      $("#acc-host").value = acc.host;
      $("#acc-port").value = acc.port;
      $("#acc-encryption").value = acc.encryption;
      $("#acc-username").value = acc.username;
      $("#acc-password").value = "";
      $("#acc-password").required = false;
      $("#pwd-req-mark").classList.add("hidden");
      $("#pwd-edit-hint").classList.remove("hidden");
      $("#acc-from-email").value = acc.from_email;
      $("#acc-from-name").value = acc.from_name || "";
      $("#acc-config-set").value = acc.config_set || "";
      $("#acc-notes").value = acc.notes || "";
    } else if (mode === "clone" && acc) {
      $("#modal-title").textContent = "複製新增 SMTP 帳號";
      $("#acc-id").value = "";
      $("#acc-name").value = `${acc.name} (副本)`;
      $("#acc-region").value = acc.aws_region || "";
      $("#acc-host").value = acc.host;
      $("#acc-port").value = acc.port;
      $("#acc-encryption").value = acc.encryption;
      $("#acc-username").value = acc.username;
      $("#acc-password").value = "";
      $("#acc-password").required = true;
      $("#pwd-req-mark").classList.remove("hidden");
      $("#pwd-edit-hint").classList.add("hidden");
      $("#acc-from-email").value = acc.from_email;
      $("#acc-from-name").value = acc.from_name || "";
      $("#acc-config-set").value = acc.config_set || "";
      $("#acc-notes").value = acc.notes || "";
    } else {
      $("#modal-title").textContent = "新增 AWS SES / SMTP 帳號";
      $("#account-form").reset();
      $("#acc-id").value = "";
      $("#acc-region").value = "us-east-1";
      $("#acc-host").value = "email-smtp.us-east-1.amazonaws.com";
      $("#acc-port").value = 587;
      $("#acc-encryption").value = "STARTTLS";
      $("#acc-password").required = true;
      $("#pwd-req-mark").classList.remove("hidden");
      $("#pwd-edit-hint").classList.add("hidden");
    }

    $("#account-modal").classList.remove("hidden");
  }

  function closeAccountModal() {
    $("#account-modal").classList.add("hidden");
  }

  // ==================== TEMPLATES FOR TEST SEND ====================
  function applyEmailTemplate(type) {
    const nowStr = new Date().toLocaleString("zh-TW", { hour12: false });
    const accId = Number($("#send-account-id").value);
    const acc = accounts.find((a) => a.id === accId);
    const hostInfo = acc ? `${acc.host}:${acc.port} (${acc.encryption})` : "AWS SES SMTP";
    const regionInfo = acc?.aws_region || "custom";

    if (type === "text") {
      $("#send-content-mode").value = "text";
      updateContentModeVisibility();
      $("#send-subject").value = `[AWS SMTP 純文字測試] ${regionInfo} - ${nowStr}`;
      $("#send-body-text").value =
        `您好，\n\n這是一封透過 AWS SES / SMTP 測試工具發出的純文字測試郵件。\n` +
        `- 發送時間：${nowStr}\n` +
        `- SMTP 伺服器：${hostInfo}\n` +
        `- AWS Region：${regionInfo}\n\n` +
        `若您收到此信件，代表您的 SMTP 憑證、TLS 加密連線與寄件網域驗證均運作正常！`;
    } else {
      $("#send-content-mode").value = "html";
      updateContentModeVisibility();
      $("#send-subject").value = `[AWS SES SMTP 測試成功] ${regionInfo} 發信驗證 (${nowStr})`;
      $("#send-body-html").value = `<div style="font-family: -apple-system, 'Microsoft JhengHei', sans-serif; max-width: 600px; margin: 0 auto; border: 1px solid #e2e8f0; border-radius: 10px; overflow: hidden;">
  <div style="background: #232f3e; color: #ffffff; padding: 18px 24px;">
    <span style="background: #ff9900; color: #111827; font-weight: bold; font-size: 12px; padding: 3px 8px; border-radius: 4px;">AWS SES</span>
    <h2 style="margin: 10px 0 0; font-size: 19px;">SMTP 發信配置測試成功</h2>
  </div>
  <div style="padding: 22px 24px; color: #1e293b; line-height: 1.6;">
    <p>您好，這是一封由 <strong>AWS SMTP 帳號管理與測試工具</strong> 發出的 HTML 診斷測試信件。</p>
    <table style="width: 100%; border-collapse: collapse; margin: 16px 0; font-size: 14px; background: #f8fafc;">
      <tr>
        <td style="padding: 8px 12px; border: 1px solid #e2e8f0; color: #64748b;">帳號名稱</td>
        <td style="padding: 8px 12px; border: 1px solid #e2e8f0; font-weight: 600;">${escapeHtml(acc?.name || "預設測試帳號")}</td>
      </tr>
      <tr>
        <td style="padding: 8px 12px; border: 1px solid #e2e8f0; color: #64748b;">SMTP 主機與協定</td>
        <td style="padding: 8px 12px; border: 1px solid #e2e8f0; font-family: monospace;">${escapeHtml(hostInfo)}</td>
      </tr>
      <tr>
        <td style="padding: 8px 12px; border: 1px solid #e2e8f0; color: #64748b;">AWS Region</td>
        <td style="padding: 8px 12px; border: 1px solid #e2e8f0;">${escapeHtml(regionInfo)}</td>
      </tr>
      <tr>
        <td style="padding: 8px 12px; border: 1px solid #e2e8f0; color: #64748b;">發送時間</td>
        <td style="padding: 8px 12px; border: 1px solid #e2e8f0;">${escapeHtml(nowStr)}</td>
      </tr>
    </table>
    <p style="color: #059669; font-weight: 600;">✓ TLS 握手、SMTP 身份驗證與 MIME 編碼發送皆已完成。</p>
  </div>
</div>`;
      refreshHtmlPreview();
    }
  }

  function updateContentModeVisibility() {
    const mode = $("#send-content-mode").value;
    if (mode === "text") {
      $("#group-body-html").classList.add("hidden");
      $("#group-body-text").classList.remove("hidden");
    } else if (mode === "html") {
      $("#group-body-html").classList.remove("hidden");
      $("#group-body-text").classList.add("hidden");
    } else {
      $("#group-body-html").classList.remove("hidden");
      $("#group-body-text").classList.remove("hidden");
    }
  }

  function refreshHtmlPreview() {
    const frame = $("#html-preview-frame");
    if (!frame.classList.contains("hidden")) {
      frame.srcdoc = $("#send-body-html").value;
    }
  }

  // ==================== INSPECT MODAL & LOGS ====================
  function openInspectModal({ title, success, message, diagnosis, metaItems, smtpLog }) {
    $("#inspect-title").textContent = title;
    const banner = $("#inspect-banner");
    banner.className = `status-banner ${success ? "ok" : "fail"}`;
    banner.textContent = message;

    const diagBox = $("#inspect-diagnosis");
    if (diagnosis) {
      diagBox.textContent = `排錯建議：${diagnosis}`;
      diagBox.classList.remove("hidden");
    } else {
      diagBox.classList.add("hidden");
    }

    $("#inspect-meta").innerHTML = (metaItems || [])
      .map(
        (m) =>
          `<div class="meta-item"><span class="k">${escapeHtml(m.k)}</span><span class="v">${escapeHtml(m.v)}</span></div>`
      )
      .join("");

    $("#inspect-log").textContent = smtpLog || "(無 SMTP 協定日誌輸出)";
    $("#inspect-modal").classList.remove("hidden");
  }

  async function loadLogs() {
    const data = await apiFetch("/api/logs?limit=50");
    sendLogs = data.logs || [];
    const tbody = $("#logs-tbody");
    if (!sendLogs.length) {
      tbody.innerHTML = `<tr><td colspan="7" class="center muted">目前尚無任何測試發信記錄</td></tr>`;
      return;
    }
    tbody.innerHTML = sendLogs
      .map((log) => {
        const badge =
          log.status === "SUCCESS"
            ? `<span class="badge badge-ok">成功</span>`
            : `<span class="badge badge-fail">失敗</span>`;
        const msgIdShort = log.ses_message_id
          ? `<div><code>${escapeHtml(log.ses_message_id)}</code></div>`
          : log.error_message
          ? `<div class="small" style="color:#dc2626;max-width:240px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escapeHtml(log.error_message)}</div>`
          : "";
        return `
          <tr>
            <td style="white-space:nowrap;">${escapeHtml(log.created_at)}</td>
            <td>${badge}</td>
            <td>
              <strong>${escapeHtml(log.account_name)}</strong>
              <div class="small muted">${escapeHtml(log.smtp_host)}</div>
            </td>
            <td>
              <div><code>${escapeHtml(log.from_addr)}</code></div>
              <div class="small muted">&rarr; ${escapeHtml(log.to_addrs)}</div>
            </td>
            <td>${escapeHtml(log.subject)}</td>
            <td>
              <div>${log.duration_ms} ms</div>
              ${msgIdShort}
            </td>
            <td>
              <button class="btn btn-outline btn-sm act-view-log" data-log-id="${log.id}" type="button">詳情 / 日誌</button>
            </td>
          </tr>
        `;
      })
      .join("");
  }

  // ==================== EVENT BINDINGS ====================
  function bindEvents() {
    // Tabs
    $$(".nav-tab").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.tab));
    });

    // New Account buttons
    $("#btn-new-account").addEventListener("click", () => openAccountModal("create"));
    $("#btn-empty-new-account").addEventListener("click", () => openAccountModal("create"));
    $("#btn-close-modal").addEventListener("click", closeAccountModal);
    $("#btn-modal-cancel").addEventListener("click", closeAccountModal);

    // Region selector auto-fills host
    $("#acc-region").addEventListener("change", (e) => {
      const opt = e.target.selectedOptions[0];
      const host = opt?.dataset?.host;
      if (host) {
        $("#acc-host").value = host;
      }
    });

    // Encryption selector auto-adjusts default port
    $("#acc-encryption").addEventListener("change", (e) => {
      const val = e.target.value;
      const curPort = Number($("#acc-port").value);
      if (val === "SSL/TLS" && (curPort === 587 || curPort === 25)) {
        $("#acc-port").value = 465;
      } else if (val === "STARTTLS" && curPort === 465) {
        $("#acc-port").value = 587;
      }
    });

    // Port chips
    $$(".chip-btn").forEach((chip) => {
      chip.addEventListener("click", () => {
        $("#acc-port").value = chip.dataset.port;
        $("#acc-encryption").value = chip.dataset.enc;
      });
    });

    // Toggle password visibility
    $("#btn-toggle-pwd").addEventListener("click", () => {
      const input = $("#acc-password");
      const isPwd = input.type === "password";
      input.type = isPwd ? "text" : "password";
      $("#btn-toggle-pwd").textContent = isPwd ? "隱藏" : "顯示";
    });

    // Test connection inside modal
    $("#btn-modal-test").addEventListener("click", async () => {
      const btn = $("#btn-modal-test");
      const box = $("#modal-test-result");
      btn.disabled = true;
      btn.textContent = "連線測試中...";
      box.classList.remove("hidden");
      box.innerHTML = `<div class="status-banner">正在連線至 ${escapeHtml($("#acc-host").value)}:${escapeHtml($("#acc-port").value)} ...</div>`;

      try {
        const accIdVal = $("#acc-id").value ? Number($("#acc-id").value) : null;
        const res = await apiFetch("/api/accounts/test-raw", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            account_id: accIdVal,
            host: $("#acc-host").value,
            port: Number($("#acc-port").value),
            encryption: $("#acc-encryption").value,
            username: $("#acc-username").value,
            password: $("#acc-password").value,
          }),
        });
        box.innerHTML = `
          <div class="status-banner ${res.success ? "ok" : "fail"}">
            ${res.success ? "✓ " : "✗ "}${escapeHtml(res.message)}
          </div>
          ${
            res.diagnosis_hint
              ? `<div class="diagnosis-box">排錯建議：${escapeHtml(res.diagnosis_hint)}</div>`
              : ""
          }
        `;
        if (accIdVal) await loadAccounts();
      } catch (err) {
        box.innerHTML = `<div class="status-banner fail">測試失敗：${escapeHtml(err.message)}</div>`;
      } finally {
        btn.disabled = false;
        btn.textContent = "測試連線與認證";
      }
    });

    // Save Account
    $("#account-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const btn = $("#btn-modal-save");
      btn.disabled = true;
      const id = $("#acc-id").value;
      const payload = {
        name: $("#acc-name").value,
        aws_region: $("#acc-region").value,
        host: $("#acc-host").value,
        port: Number($("#acc-port").value),
        encryption: $("#acc-encryption").value,
        username: $("#acc-username").value,
        password: $("#acc-password").value,
        from_email: $("#acc-from-email").value,
        from_name: $("#acc-from-name").value,
        config_set: $("#acc-config-set").value,
        notes: $("#acc-notes").value,
      };

      try {
        let savedAcc;
        if (id) {
          const res = await apiFetch(`/api/accounts/${id}`, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
          });
          savedAcc = res.account;
          showToast(`已更新帳號「${savedAcc.name}」`);
        } else {
          const res = await apiFetch("/api/accounts", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
          });
          savedAcc = res.account;
          showToast(`已新增帳號「${savedAcc.name}」`);
        }
        closeAccountModal();
        await loadAccounts();
        populateSendAccountSelect(savedAcc.id);
      } catch (err) {
        showToast(`儲存失敗：${err.message}`);
      } finally {
        btn.disabled = false;
      }
    });

    // Account Card Actions (Delegation)
    $("#accounts-grid").addEventListener("click", async (e) => {
      const btn = e.target.closest("button[data-id]");
      if (!btn) return;
      const id = Number(btn.dataset.id);
      const acc = accounts.find((a) => a.id === id);
      if (!acc) return;

      if (btn.classList.contains("act-use-send")) {
        populateSendAccountSelect(id);
        applyEmailTemplate("html");
        switchTab("send");
      } else if (btn.classList.contains("act-edit")) {
        openAccountModal("edit", acc);
      } else if (btn.classList.contains("act-clone")) {
        openAccountModal("clone", acc);
      } else if (btn.classList.contains("act-delete")) {
        if (!confirm(`確定要刪除 SMTP 帳號「${acc.name}」嗎？`)) return;
        await apiFetch(`/api/accounts/${id}`, { method: "DELETE" });
        showToast(`已刪除「${acc.name}」`);
        await loadAccounts();
      } else if (btn.classList.contains("act-test-conn")) {
        const origText = btn.textContent;
        btn.disabled = true;
        btn.textContent = "測試中...";
        try {
          const res = await apiFetch(`/api/accounts/${id}/test`, { method: "POST" });
          await loadAccounts();
          openInspectModal({
            title: `連線測試結果 — ${acc.name}`,
            success: res.success,
            message: res.message,
            diagnosis: res.diagnosis_hint,
            metaItems: [
              { k: "SMTP 主機", v: `${acc.host}:${acc.port} (${acc.encryption})` },
              { k: "連線耗時", v: `${res.duration_ms} ms` },
            ],
            smtpLog: res.smtp_log,
          });
        } catch (err) {
          showToast(`測試失敗：${err.message}`);
        } finally {
          btn.disabled = false;
          btn.textContent = origText;
        }
      }
    });

    // Send Tab interactions
    $("#send-account-id").addEventListener("change", () => {
      syncSenderFromSelectedAccount();
    });
    $("#send-content-mode").addEventListener("change", updateContentModeVisibility);
    $("#btn-tpl-html").addEventListener("click", () => applyEmailTemplate("html"));
    $("#btn-tpl-text").addEventListener("click", () => applyEmailTemplate("text"));

    $("#btn-toggle-preview").addEventListener("click", () => {
      const frame = $("#html-preview-frame");
      const hidden = frame.classList.toggle("hidden");
      $("#btn-toggle-preview").textContent = hidden ? "預覽 HTML 效果" : "隱藏 HTML 預覽";
      if (!hidden) refreshHtmlPreview();
    });
    $("#send-body-html").addEventListener("input", refreshHtmlPreview);

    $("#btn-copy-log").addEventListener("click", () => {
      const logText = $("#send-smtp-log").textContent || "";
      if (!logText) {
        showToast("目前尚無日誌可複製");
        return;
      }
      navigator.clipboard.writeText(logText).then(() => showToast("已複製 SMTP 日誌"));
    });

    // Submit Test Email
    $("#send-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!accounts.length || !$("#send-account-id").value) {
        showToast("請先新增並選擇一組 SMTP 帳號");
        switchTab("accounts");
        return;
      }

      const btn = $("#btn-send-submit");
      btn.disabled = true;
      btn.textContent = "正在連線 SMTP 並發送郵件...";

      const formData = new FormData($("#send-form"));

      try {
        const res = await apiFetch("/api/send", {
          method: "POST",
          body: formData,
        });

        $("#send-result-placeholder").classList.add("hidden");
        $("#send-result-box").classList.remove("hidden");

        const banner = $("#send-status-banner");
        if (res.success) {
          banner.className = "status-banner ok";
          banner.textContent = `✓ 測試郵件發送成功！（耗時 ${res.duration_ms} ms）`;
          showToast("郵件發送成功！");
        } else {
          banner.className = "status-banner fail";
          banner.textContent = `✗ 發送失敗：${res.error_message}`;
        }

        const diagBox = $("#send-diagnosis-box");
        if (res.diagnosis_hint) {
          diagBox.textContent = `AWS SES 排錯建議：${res.diagnosis_hint}`;
          diagBox.classList.remove("hidden");
        } else {
          diagBox.classList.add("hidden");
        }

        $("#send-meta-grid").innerHTML = `
          <div class="meta-item">
            <span class="k">AWS SES Message ID</span>
            <span class="v">${escapeHtml(res.ses_message_id || "(無 / 非 SES 回應)")}</span>
          </div>
          <div class="meta-item">
            <span class="k">總耗時</span>
            <span class="v">${res.duration_ms} ms</span>
          </div>
        `;

        $("#send-smtp-log").textContent = res.smtp_log || "(無 SMTP 協定輸出)";
      } catch (err) {
        showToast(`發送請求失敗：${err.message}`);
      } finally {
        btn.disabled = false;
        btn.textContent = "立即發送測試郵件";
      }
    });

    // Logs Tab actions
    $("#btn-refresh-logs").addEventListener("click", loadLogs);
    $("#btn-clear-logs").addEventListener("click", async () => {
      if (!confirm("確定要清空所有歷史發送記錄嗎？")) return;
      await apiFetch("/api/logs", { method: "DELETE" });
      showToast("已清空歷史記錄");
      loadLogs();
    });

    $("#logs-tbody").addEventListener("click", (e) => {
      const btn = e.target.closest(".act-view-log");
      if (!btn) return;
      const logId = Number(btn.dataset.logId);
      const item = sendLogs.find((l) => l.id === logId);
      if (!item) return;

      openInspectModal({
        title: `發信記錄詳情 #${item.id}`,
        success: item.status === "SUCCESS",
        message:
          item.status === "SUCCESS"
            ? `發送成功 (${item.duration_ms} ms)`
            : `發送失敗：${item.error_message}`,
        diagnosis: item.diagnosis_hint,
        metaItems: [
          { k: "發送時間", v: item.created_at },
          { k: "使用帳號", v: `${item.account_name} (${item.smtp_host})` },
          { k: "寄件者", v: item.from_addr },
          { k: "收件者", v: item.to_addrs },
          { k: "SES Message ID", v: item.ses_message_id || "-" },
          { k: "耗時", v: `${item.duration_ms} ms` },
        ],
        smtpLog: item.smtp_log,
      });
    });

    // Close inspect modal
    $("#btn-close-inspect").addEventListener("click", () => {
      $("#inspect-modal").classList.add("hidden");
    });

    // Change Password Modal & Logout
    const closePwdModal = () => {
      $("#password-modal").classList.add("hidden");
      $("#change-pwd-form").reset();
    };
    $("#btn-open-pwd-modal").addEventListener("click", () => {
      $("#change-pwd-form").reset();
      $("#password-modal").classList.remove("hidden");
    });
    $("#btn-close-pwd-modal").addEventListener("click", closePwdModal);
    $("#btn-cancel-pwd-modal").addEventListener("click", closePwdModal);

    $("#change-pwd-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const curPwd = $("#cur-login-pwd").value;
      const newPwd = $("#new-login-pwd").value;
      const confirmPwd = $("#confirm-login-pwd").value;
      if (newPwd !== confirmPwd) {
        showToast("新密碼與確認密碼不一致");
        return;
      }
      const btn = $("#btn-save-pwd");
      btn.disabled = true;
      try {
        await apiFetch("/api/auth/change-password", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            current_password: curPwd,
            new_password: newPwd,
          }),
        });
        closePwdModal();
        showToast("管理員登入密碼已更新！");
      } catch (err) {
        showToast(`修改失敗：${err.message}`);
      } finally {
        btn.disabled = false;
      }
    });

    $("#btn-logout").addEventListener("click", async () => {
      if (!confirm("確定要登出管理系統嗎？")) return;
      await fetch("/api/auth/logout", { method: "POST" });
      window.location.href = "/login";
    });
  }

  // ==================== INIT ====================
  async function init() {
    bindEvents();
    const initialTab = document.body.dataset.initialTab || "accounts";
    switchTab(initialTab, false);
    await Promise.all([loadAwsRegions(), loadAccounts()]);
    applyEmailTemplate("html");
  }

  document.addEventListener("DOMContentLoaded", init);
})();
