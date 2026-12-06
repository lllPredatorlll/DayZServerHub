(() => {
  const REPO = "lllPredatorlll/DayZServerHub";
  const FALLBACK_RELEASE = {
    version: "1.0.5",
    tag: "v1.0.5",
    installerUrl: `https://github.com/${REPO}/releases/download/v1.0.5/DayZServerHub_Setup_1.0.5.exe`,
    installerName: "DayZServerHub_Setup_1.0.5.exe",
    installerSize: 52448008,
    portableUrl: `https://github.com/${REPO}/releases/download/v1.0.5/DayZServerHub.exe`,
    portableName: "DayZServerHub.exe",
    portableSize: 50811689,
    sha256: "a53a280770e66b643e70ba5818934dfac406b684b95773260bc7242364de607e",
    htmlUrl: `https://github.com/${REPO}/releases/tag/v1.0.5`,
    publishedAt: "",
    notes:
      "• Replaced manual server subscriptions with automatic Downloaded Servers (DL badge, Downloaded-only filter, seamless settings migration).\n" +
      "• Pre-launch mod verification & automatic Steam Workshop update checks before launching DayZ.\n" +
      "• Overlap-aware server removal and unused mod cleanup based on your downloaded servers.",
  };

  const I18N = {
    ru: {
      page_title: "DayZServerHub — Современный лаунчер DayZ Standalone",
      nav_features: "Возможности",
      nav_owners: "Владельцам серверов",
      nav_download: "Скачать",
      nav_faq: "FAQ",
      nav_cta: "Скачать",
      pill_steam: "STEAMWORKS READY",
      hero_badge_os: "WINDOWS 10 / 11 • 64-BIT • БЕСПЛАТНО",
      hero_title_1: "Быстрый лаунчер DayZ с ",
      hero_title_2: "нативным Steam Workshop",
      hero_desc:
        "Автопроверка и обновление модов перед запуском, скачанные серверы с умной очисткой пересечений, автопоиск Discord и мгновенное автообновление — в едином тёмном интерфейсе от MoDiE Software.",
      hero_dl_installer: "Скачать установщик",
      hero_dl_portable: "Portable .exe",
      hero_all_releases: "Все релизы",
      meta_version: "Версия:",
      meta_size: "Размер:",
      meta_langs: "Языков:",
      meta_langs_val: "8 (RU / EN / UK / DE / FR / ES / PL / ZH)",
      sha_copy_hint: "Нажмите, чтобы скопировать SHA-256",
      copied_toast: "Скопировано в буфер обмена",
      mock_online: "ОНЛАЙН: 4 218",
      mock_steam: "СТИМ ПОДКЛЮЧЁН",
      mock_tab_servers: "Серверы",
      mock_tab_mods: "Моды",
      mock_tab_discord: "Discord",
      mock_search_ph: "Поиск сервера или карты...",
      mock_col_server: "Сервер",
      mock_col_players: "Игроки",
      mock_col_ping: "Пинг",
      mock_col_action: "Действие",
      mock_play: "ИГРАТЬ",
      mock_sub: "СКАЧАН",
      mock_mods_count: "Установлено модов: 120 • Используются: 53 • Лишних: 67",
      mock_cleanup_btn: "ОЧИСТИТЬ НЕИСПОЛЬЗУЕМЫЕ",
      mock_mod_col: "Мод Steam Workshop",
      mock_mod_size: "Размер",
      mock_mod_state: "Статус",
      mock_kept: "СКАЧАН",
      mock_unused: "НЕ ИСПОЛЬЗУЕТСЯ",
      mock_discord_title: "Автоматическое определение Discord сервера",
      mock_discord_sub: "Лаунчер находит ссылку из Steam Workshop, mod.cpp и названия сервера автоматически.",
      mock_status_left: "Серверов: 4 218 • Скачанных: 3",
      mock_status_right: "Обновлено до актуальной версии",
      feat_kicker: "Возможности",
      feat_title: "Сделано для игроков и владельцев серверов DayZ",
      feat_sub:
        "Никаких лишних обёрток и браузеров — чистый десктопный интерфейс с прямым доступом к Steamworks SDK.",
      f1_t: "Нативный Steamworks SDK",
      f1_d: "Прямая работа с ISteamUGC (AppID 221100): установка, обновление и отписка от модов с прогрессом в реальном времени и плавной передачей сессии при запуске игры.",
      f2_t: "Скачанные серверы и автопроверка",
      f2_d: "Перед запуском лаунчер проверяет все моды и их обновления в Steam Workshop, автоматически добавляя сервер в «Скачанные» с защитой общих модов при удалении.",
      f3_t: "Очистка неиспользуемых модов",
      f3_d: "Кнопка в разделе «Моды» находит все моды вне ваших скачанных серверов и предлагает безопасный предпросмотр: «Только отписаться» или «Отписаться и удалить».",
      f4_t: "Автопоиск Discord серверов",
      f4_d: "Кнопка Discord в каждой строке сервера: автоопределение из описаний модов Steam Workshop, mod.cpp / meta.cpp и названия сервера + ручное редактирование.",
      f5_t: "8 языков интерфейса",
      f5_d: "Мгновенное переключение между Русским, English, Українською, Deutsch, Français, Español, Polski и 简体中文 без перезапуска приложения.",
      f6_t: "Автообновление + SHA-256",
      f6_d: "Проверка GitHub Releases при запуске с полоской прогресса внизу окна и автоматическая установка новой версии с проверкой контрольной суммы.",
      lang_strip_label: "Поддерживаемые языки интерфейса:",
      owner_kicker: "Для владельцев серверов",
      owner_title: "Автоматическая кнопка Discord для вашего сервера",
      owner_sub:
        "Добавьте одну строку в описание любого мода вашего сервера в Steam Workshop (или в mod.cpp / meta.cpp) — и ссылка на ваш Discord появится у всех игроков DayZServerHub автоматически.",
      owner_card1_t: "Генератор тега для Steam Workshop",
      owner_input_ph: "Вставьте ссылку, например https://discord.gg/your_invite",
      owner_copy_btn: "Копировать тег",
      owner_hint: "Вставьте эту строку в описание серверного модпака в Steam Workshop — даже до скачивания модов игроками лаунчер подхватит ссылку.",
      owner_card2_t: "Все поддерживаемые форматы",
      owner_alt_1: "В описании мода Steam Workshop или метаданных:",
      owner_alt_2: "В файле mod.cpp / meta.cpp вашего серверного пака:",
      owner_alt_3: "Поле action внутри ServerPack / ModPack:",
      owner_alt_4: "Или прямо в названии сервера: discord.gg/ваш_код",
      dl_kicker: "Загрузка",
      dl_title: "Скачать DayZServerHub для Windows",
      dl_sub: "Ссылки обновляются автоматически из последнего релиза GitHub Releases.",
      dl_rec_badge: "РЕКОМЕНДУЕТСЯ",
      dl_inst_title: "Установщик Windows (Setup)",
      dl_inst_desc:
        "Официальный установщик Inno Setup: создаёт ярлыки в «Пуск» и на рабочем столе, поддерживает обновление поверх старой версии с сохранением всех настроек и скачанных серверов.",
      dl_inst_btn: "Скачать установщик",
      dl_port_badge: "PORTABLE",
      dl_port_title: "Портативный DayZServerHub.exe",
      dl_port_desc:
        "Один автономный исполняемый файл без установки. Подходит для запуска из любой папки; встроенное автообновление также поддерживается.",
      dl_port_btn: "Скачать Portable .exe",
      dl_notes_title: "Что нового в релизе",
      dl_github_link: "Открыть на GitHub →",
      faq_kicker: "Вопросы и ответы",
      faq_title: "Частые вопросы (FAQ)",
      faq1_q: "Нужен ли запущенный Steam для работы лаунчера?",
      faq1_a: "Да, для загрузки, обновления и отписки от модов Steam Workshop через официальный Steamworks SDK требуется запущенный клиент Steam с купленной игрой DayZ. После запуска DayZ лаунчер корректно освобождает сессию Steamworks и автоматически переподключается после выхода из игры.",
      faq2_q: "Как работает кнопка «Очистить неиспользуемые» в разделе «Моды»?",
      faq2_a: "Лаунчер сканирует все установленные и подписанные в Steam Workshop моды и сравнивает их со списком модов ваших скачанных серверов. Перед любым действием открывается окно предпросмотра со списком лишних модов (с галочками) и списком защищённых модов с указанием серверов, которым они нужны.",
      faq3_q: "Как обновляется DayZServerHub?",
      faq3_a: "При каждом запуске лаунчер проверяет GitHub Releases в фоновом режиме. При выходе новой версии внизу окна появляется кнопка «ОБНОВИТЬ» — новая версия скачивается с проверкой SHA-256 и устанавливается автоматически.",
      faq4_q: "Сохранятся ли мои настройки и скачанные серверы при обновлении?",
      faq4_a: "Да. Все настройки, избранные и скачанные серверы хранятся отдельно в папке профиля пользователя (%APPDATA%\\DayZServerHub) и полностью сохраняются при автообновлении и переустановке.",
      faq5_q: "Можно ли использовать приложение бесплатно?",
      faq5_a: "Да, DayZServerHub полностью бесплатен для игроков. При этом исходный код и бренд защищены лицензией All Rights Reserved (MoDiE Software) — копирование, изменение и коммерческое использование без разрешения запрещены.",
      comm_kicker: "Сообщество",
      comm_title: "Официальный Discord DayZServerHub",
      comm_sub:
        "Присоединяйтесь к сообществу MoDiE Software: анонсы обновлений, помощь с настройкой лаунчера, предложения новых функций и поддержка владельцев серверов.",
      comm_b1: "Оперативные новости о релизах и новых возможностях лаунчера",
      comm_b2: "Техническая поддержка и быстрые ответы от разработчика MoDiE",
      comm_b3: "Идеи, баг-репорты и голосования за следующие функции",
      comm_b4: "Помощь владельцам DayZ-серверов с настройкой автопоиска Discord",
      comm_join_btn: "Войти в Discord сервер",
      comm_issues_btn: "GitHub Issues",
      comm_online_label: "ОНЛАЙН",
      footer_license: "Лицензия",
      footer_rights: "© 2026 MoDiE Software (MoDiE) • Все права защищены",
    },
    en: {
      page_title: "DayZServerHub — Modern DayZ Standalone Launcher",
      nav_features: "Features",
      nav_owners: "Server Owners",
      nav_download: "Download",
      nav_faq: "FAQ",
      nav_cta: "Download",
      pill_steam: "STEAMWORKS READY",
      hero_badge_os: "WINDOWS 10 / 11 • 64-BIT • FREE",
      hero_title_1: "Fast DayZ Launcher with ",
      hero_title_2: "Native Steam Workshop",
      hero_desc:
        "Pre-launch mod & update verification, downloaded servers with overlap-aware unused mod cleanup, automatic server Discord discovery, and one-click SHA-256 self-updates — in a stealth dark UI by MoDiE Software.",
      hero_dl_installer: "Download Installer",
      hero_dl_portable: "Portable .exe",
      hero_all_releases: "All Releases",
      meta_version: "Version:",
      meta_size: "Size:",
      meta_langs: "Languages:",
      meta_langs_val: "8 (EN / RU / UK / DE / FR / ES / PL / ZH)",
      sha_copy_hint: "Click to copy SHA-256",
      copied_toast: "Copied to clipboard",
      mock_online: "ONLINE: 4,218",
      mock_steam: "STEAM CONNECTED",
      mock_tab_servers: "Servers",
      mock_tab_mods: "Mods",
      mock_tab_discord: "Discord",
      mock_search_ph: "Search server or map...",
      mock_col_server: "Server",
      mock_col_players: "Players",
      mock_col_ping: "Ping",
      mock_col_action: "Action",
      mock_play: "PLAY",
      mock_sub: "DOWNLOADED",
      mock_mods_count: "Installed mods: 120 • Used: 53 • Unused: 67",
      mock_cleanup_btn: "CLEANUP UNUSED",
      mock_mod_col: "Steam Workshop Mod",
      mock_mod_size: "Size",
      mock_mod_state: "Status",
      mock_kept: "DOWNLOADED",
      mock_unused: "UNUSED",
      mock_discord_title: "Automatic Server Discord Discovery",
      mock_discord_sub: "Automatically extracts server Discord links from Steam Workshop, mod.cpp, and server names.",
      mock_status_left: "Servers: 4,218 • Downloaded: 3",
      mock_status_right: "Up to date",
      feat_kicker: "Capabilities",
      feat_title: "Built for DayZ Players & Server Owners",
      feat_sub:
        "Zero bloated web wrappers — a fast native Windows desktop UI with direct Steamworks SDK integration.",
      f1_t: "Native Steamworks SDK",
      f1_d: "Direct ISteamUGC integration (AppID 221100): install, update, and unsubscribe from Workshop mods with live progress and seamless Steam handoff when launching DayZ.",
      f2_t: "Downloaded Servers & Pre-Launch Check",
      f2_d: "Before launching, DayZServerHub verifies every required mod & Steam Workshop update, automatically tracking downloaded servers and protecting shared mods on removal.",
      f3_t: "Unused Mods Cleanup",
      f3_d: "One button in the Mods tab finds all Workshop mods outside your downloaded servers with a safe preview: choose Unsubscribe Only or Unsubscribe & Delete.",
      f4_t: "Server Discord Auto-Discovery",
      f4_d: "One-click Discord button per server with automatic link discovery from Steam Workshop mod descriptions, mod.cpp / meta.cpp, and server names.",
      f5_t: "8 UI Languages",
      f5_d: "Instant live switching across English, Русский, Українська, Deutsch, Français, Español, Polski, and 简体中文 without restarting the app.",
      f6_t: "Auto-Updates + SHA-256",
      f6_d: "Checks GitHub Releases on startup with an inline progress bar and applies verified self-updates automatically in one click.",
      lang_strip_label: "Supported interface languages:",
      owner_kicker: "For Server Owners",
      owner_title: "Automatic Discord Button for Your Server",
      owner_sub:
        "Add a single tag to your server mod's Steam Workshop description (or mod.cpp / meta.cpp) so every DayZServerHub player gets your official Discord button automatically.",
      owner_card1_t: "Steam Workshop Tag Generator",
      owner_input_ph: "Paste your invite, e.g. https://discord.gg/your_invite",
      owner_copy_btn: "Copy Tag",
      owner_hint: "Paste this line into your server modpack description on Steam Workshop — DayZServerHub detects it even before players download your mods.",
      owner_card2_t: "All Supported Formats",
      owner_alt_1: "In Steam Workshop mod description or metadata:",
      owner_alt_2: "Inside your server pack mod.cpp / meta.cpp:",
      owner_alt_3: "Using action inside ServerPack / ModPack:",
      owner_alt_4: "Or directly inside the server name: discord.gg/your_code",
      dl_kicker: "Download",
      dl_title: "Download DayZServerHub for Windows",
      dl_sub: "Download links stay automatically synced with the latest GitHub Release.",
      dl_rec_badge: "RECOMMENDED",
      dl_inst_title: "Windows Installer (Setup)",
      dl_inst_desc:
        "Official Inno Setup installer: adds Start Menu and Desktop shortcuts, upgrades existing installations in place, and keeps all settings & downloaded servers.",
      dl_inst_btn: "Download Installer",
      dl_port_badge: "PORTABLE",
      dl_port_title: "Portable DayZServerHub.exe",
      dl_port_desc:
        "Single standalone executable with no installation required. Run from any folder with full built-in auto-updater support.",
      dl_port_btn: "Download Portable .exe",
      dl_notes_title: "Release Notes",
      dl_github_link: "View on GitHub →",
      faq_kicker: "Questions & Answers",
      faq_title: "Frequently Asked Questions",
      faq1_q: "Does Steam need to be running?",
      faq1_a: "Yes. Installing, updating, and unsubscribing from Steam Workshop mods uses the official Steamworks SDK and requires Steam running with DayZ owned. When you launch DayZ, DayZServerHub cleanly hands off the Steam session and reconnects automatically after you exit the game.",
      faq2_q: "How does Cleanup Unused Mods work?",
      faq2_a: "It compares all installed and Steam-subscribed Workshop mods against every server in your Downloaded list. Before changing anything, a preview dialog shows checkable unused mods alongside a protected list of kept mods and the downloaded servers that require them.",
      faq3_q: "How do updates work?",
      faq3_a: "On launch, DayZServerHub checks GitHub Releases silently in the background. When a new version is available, an inline Update button appears at the bottom of the window, downloads the binary, verifies its SHA-256 checksum, and swaps it automatically.",
      faq4_q: "Will my settings and downloaded servers be preserved when updating?",
      faq4_a: "Yes. All settings, favorites, and downloaded servers are stored in %APPDATA%\\DayZServerHub and remain intact across both auto-updates and installer upgrades.",
      faq5_q: "Is DayZServerHub free to use?",
      faq5_a: "Yes, DayZServerHub is completely free for players. Source code and branding are proprietary (All Rights Reserved by MoDiE Software) — unauthorized redistribution, modification, or commercial use is prohibited.",
      comm_kicker: "Community",
      comm_title: "Official DayZServerHub Discord",
      comm_sub:
        "Join the MoDiE Software community for release announcements, launcher troubleshooting, feature requests, and server owner Discord setup help.",
      comm_b1: "Release announcements and early previews of upcoming features",
      comm_b2: "Technical support and direct feedback with developer MoDiE",
      comm_b3: "Feature suggestions, bug reports, and community polls",
      comm_b4: "Help for DayZ server owners setting up automatic Discord discovery",
      comm_join_btn: "Join Discord Server",
      comm_issues_btn: "GitHub Issues",
      comm_online_label: "ONLINE",
      footer_license: "License",
      footer_rights: "© 2026 MoDiE Software (MoDiE) • All Rights Reserved",
    },
  };

  let currentLang = localStorage.getItem("dayzhub_site_lang") || (navigator.language?.toLowerCase().startsWith("ru") ? "ru" : "en");
  if (!I18N[currentLang]) currentLang = "ru";

  let releaseData = { ...FALLBACK_RELEASE };

  function formatBytes(bytes) {
    if (!bytes || bytes <= 0) return "—";
    const mb = bytes / (1024 * 1024);
    return `${mb.toFixed(1)} MB`;
  }

  let toastTimer = null;
  function showToast(msg) {
    const el = document.getElementById("toast");
    if (!el) return;
    el.textContent = msg;
    el.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove("show"), 2200);
  }

  async function copyText(text) {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
    }
    showToast(I18N[currentLang].copied_toast);
  }

  function applyTranslations() {
    const dict = I18N[currentLang];
    document.documentElement.lang = currentLang;
    document.title = dict.page_title;

    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const key = el.getAttribute("data-i18n");
      if (dict[key] !== undefined) el.textContent = dict[key];
    });

    document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
      const key = el.getAttribute("data-i18n-placeholder");
      if (dict[key] !== undefined) el.setAttribute("placeholder", dict[key]);
    });

    document.querySelectorAll("[data-lang-btn]").forEach((btn) => {
      btn.classList.toggle("active", btn.getAttribute("data-lang-btn") === currentLang);
    });

    renderReleaseUI();
  }

  function renderReleaseUI() {
    const dict = I18N[currentLang];
    const ver = releaseData.version;
    const tag = releaseData.tag || `v${ver}`;

    document.querySelectorAll("[data-version]").forEach((el) => {
      el.textContent = tag;
    });

    const heroInst = document.getElementById("hero-dl-installer");
    if (heroInst) {
      heroInst.href = releaseData.installerUrl;
      heroInst.querySelector(".btn-label").textContent = `${dict.hero_dl_installer} ${tag}`;
    }

    const heroPort = document.getElementById("hero-dl-portable");
    if (heroPort) {
      heroPort.href = releaseData.portableUrl;
    }

    const navDl = document.getElementById("nav-dl-btn");
    if (navDl) {
      navDl.href = releaseData.installerUrl;
    }

    const instBtn = document.getElementById("card-dl-installer");
    if (instBtn) {
      instBtn.href = releaseData.installerUrl;
      instBtn.querySelector(".btn-label").textContent = `${dict.dl_inst_btn} (${tag})`;
    }

    const portBtn = document.getElementById("card-dl-portable");
    if (portBtn) {
      portBtn.href = releaseData.portableUrl;
      portBtn.querySelector(".btn-label").textContent = `${dict.dl_port_btn} (${tag})`;
    }

    const instSize = document.getElementById("installer-size");
    if (instSize) instSize.textContent = formatBytes(releaseData.installerSize);

    const heroSize = document.getElementById("hero-size");
    if (heroSize) heroSize.textContent = formatBytes(releaseData.installerSize);

    const portSize = document.getElementById("portable-size");
    if (portSize) portSize.textContent = formatBytes(releaseData.portableSize);

    const shaText = document.getElementById("sha-value");
    if (shaText) {
      const shortSha = releaseData.sha256 ? `${releaseData.sha256.slice(0, 16)}…${releaseData.sha256.slice(-8)}` : "—";
      shaText.textContent = `SHA-256: ${shortSha}`;
    }

    const notesEl = document.getElementById("release-notes-body");
    if (notesEl) {
      notesEl.textContent = releaseData.notes || FALLBACK_RELEASE.notes;
    }

    const ghLink = document.getElementById("release-gh-link");
    if (ghLink) ghLink.href = releaseData.htmlUrl;
  }

  async function fetchLatestRelease() {
    try {
      const res = await fetch(`https://api.github.com/repos/${REPO}/releases/latest`, {
        headers: { Accept: "application/vnd.github+json" },
      });
      if (!res.ok) throw new Error("GitHub API status " + res.status);
      const data = await res.json();
      const tag = String(data.tag_name || FALLBACK_RELEASE.tag).trim();
      const version = tag.replace(/^[vV]/, "");
      const assets = Array.isArray(data.assets) ? data.assets : [];

      const installer = assets.find((a) => /setup.*\.exe$/i.test(a.name || ""));
      const portable = assets.find((a) => /^dayzserverhub\.exe$/i.test(a.name || ""));
      const shaAsset = assets.find((a) => /\.sha256$/i.test(a.name || ""));

      releaseData = {
        ...releaseData,
        version,
        tag,
        htmlUrl: data.html_url || releaseData.htmlUrl,
        publishedAt: data.published_at || "",
        notes: (data.body || "").trim() || releaseData.notes,
        installerUrl: installer?.browser_download_url || releaseData.installerUrl,
        installerName: installer?.name || releaseData.installerName,
        installerSize: installer?.size || releaseData.installerSize,
        portableUrl: portable?.browser_download_url || releaseData.portableUrl,
        portableName: portable?.name || releaseData.portableName,
        portableSize: portable?.size || releaseData.portableSize,
      };

      if (shaAsset?.browser_download_url) {
        try {
          const vRes = await fetch(`https://raw.githubusercontent.com/${REPO}/main/version.json`);
          if (vRes.ok) {
            const vJson = await vRes.json();
            if (vJson.sha256 && vJson.version === version) {
              releaseData.sha256 = String(vJson.sha256).trim().toLowerCase();
            }
          }
        } catch {
          // ignore secondary sha fetch failure
        }
      }

      renderReleaseUI();
    } catch {
      // Fallback to raw version.json on main branch
      try {
        const vRes = await fetch(`https://raw.githubusercontent.com/${REPO}/main/version.json`);
        if (vRes.ok) {
          const v = await vRes.json();
          releaseData = {
            ...releaseData,
            version: String(v.version || releaseData.version),
            tag: String(v.tag || `v${v.version || releaseData.version}`),
            installerUrl: v.installer_url || releaseData.installerUrl,
            portableUrl: v.download_url || releaseData.portableUrl,
            portableSize: Number(v.size || releaseData.portableSize),
            sha256: String(v.sha256 || releaseData.sha256),
            htmlUrl: v.html_url || releaseData.htmlUrl,
            notes: v.notes || releaseData.notes,
          };
          renderReleaseUI();
        }
      } catch {
        // keep baked-in fallback
      }
    }
  }

  function initScreenshotLightbox() {
    const trigger = document.getElementById("app-screenshot-trigger");
    const lightbox = document.getElementById("lightbox");
    const closeBtn = document.getElementById("lightbox-close");
    if (!trigger || !lightbox) return;

    function openBox() {
      lightbox.classList.add("open");
      lightbox.setAttribute("aria-hidden", "false");
    }

    function closeBox() {
      lightbox.classList.remove("open");
      lightbox.setAttribute("aria-hidden", "true");
    }

    trigger.addEventListener("click", openBox);
    trigger.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        openBox();
      }
    });
    closeBtn?.addEventListener("click", closeBox);
    lightbox.addEventListener("click", (e) => {
      if (e.target === lightbox) closeBox();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && lightbox.classList.contains("open")) closeBox();
    });
  }

  function initOwnerGenerator() {
    const input = document.getElementById("owner-discord-input");
    const output = document.getElementById("owner-tag-output");
    const copyBtn = document.getElementById("owner-copy-btn");

    function updateTag() {
      const raw = (input?.value || "").trim() || "https://discord.gg/your_invite";
      const normalized = /^https?:\/\//i.test(raw) ? raw : `https://${raw}`;
      if (output) output.textContent = `[DayZServerHub] ${normalized}`;
    }

    input?.addEventListener("input", updateTag);
    copyBtn?.addEventListener("click", () => {
      if (output?.textContent) copyText(output.textContent);
    });
    updateTag();
  }

  let discordPresenceCount = null;

  function renderDiscordPresence() {
    const el = document.getElementById("discord-online-text");
    if (!el) return;
    const label = I18N[currentLang].comm_online_label || "ONLINE";
    el.textContent = discordPresenceCount !== null ? `${discordPresenceCount} ${label}` : label;
  }

  async function fetchDiscordWidget() {
    try {
      const res = await fetch("https://discord.com/api/guilds/1578883127013679204/widget.json");
      if (!res.ok) return;
      const data = await res.json();
      if (typeof data.presence_count === "number") {
        discordPresenceCount = data.presence_count;
        renderDiscordPresence();
      }
      if (data.instant_invite && /^https:\/\/discord\.(gg|com)\//i.test(data.instant_invite)) {
        document.querySelectorAll("[data-discord-link]").forEach((a) => {
          a.href = data.instant_invite;
        });
      }
    } catch {
      // keep static fallback invite
    }
  }

  function initEvents() {
    document.querySelectorAll("[data-lang-btn]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const lang = btn.getAttribute("data-lang-btn");
        if (I18N[lang]) {
          currentLang = lang;
          localStorage.setItem("dayzhub_site_lang", lang);
          applyTranslations();
          renderDiscordPresence();
        }
      });
    });

    const shaBtn = document.getElementById("sha-copy-btn");
    shaBtn?.addEventListener("click", () => {
      if (releaseData.sha256) copyText(releaseData.sha256);
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    initEvents();
    initScreenshotLightbox();
    initOwnerGenerator();
    applyTranslations();
    renderDiscordPresence();
    fetchLatestRelease();
    fetchDiscordWidget();
  });
})();
