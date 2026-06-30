(function () {
    const serverUrl = "http://127.0.0.1:8001/api/event";
    const currentScript = document.currentScript;
    const siteId = currentScript ? currentScript.getAttribute("data-site-id") : "travel-seo-core";
    
    // Create a unique session seed to connect interaction paths
    const sessionId = 'sess_' + Math.random().toString(36).substring(2, 15) + Date.now().toString(36);
    let activeSections = {};

    function sendTelemetry(eventType, customData = {}) {
        const payload = {
            site_id: siteId,
            session_id: sessionId,
            path: window.location.pathname,
            url: window.location.href,
            referrer: document.referrer || "direct",
            event_name: eventType,
            meta: JSON.stringify(customData),
            timestamp: new Date().toISOString()
        };

        const jsonString = JSON.stringify(payload);

        if (navigator.sendBeacon) {
            const blob = new Blob([jsonString], { type: "application/json" });
            navigator.sendBeacon(serverUrl, blob);
        } else {
            fetch(serverUrl, {
                method: "POST",
                body: jsonString,
                headers: { "Content-Type": "application/json" },
                mode: "cors"
            }).catch(err => console.error("Telemetry line dropped:", err));
        }
    }

    // ── INTERSECTION INTELLIGENCE (Tracks section visibility) ─────────────
    function initSectionObserver() {
        const observerOptions = { root: null, threshold: 0.25 }; // Section must occupy 25% of viewport
        
        const observer = new IntersectionObserver((entries) => {
            entries.forEach(entry => {
                const sectionId = entry.target.getAttribute("id") || entry.target.className || "unknown-section";
                
                if (entry.isIntersecting) {
                    activeSections[sectionId] = Date.now();
                } else {
                    if (activeSections[sectionId]) {
                        const duration = ((Date.now() - activeSections[sectionId]) / 1000).toFixed(2);
                        if (parseFloat(duration) >= 0.5) { // Only log impressions lasting longer than 500ms
                            sendTelemetry("section_view", {
                                section_id: sectionId,
                                duration_seconds: parseFloat(duration)
                            });
                        }
                        delete activeSections[sectionId];
                    }
                }
            });
        }, observerOptions);

        // Tell the script to monitor structural content containers
        document.querySelectorAll("section, [id^='seo-'], .pricing-card, .faq-container").forEach(el => {
            observer.observe(el);
        });
    }

    // ── SCROLL DEPTH MARKS ───────────────────────────────────────────────
    let markedDepths = new Set();
    window.addEventListener("scroll", throttle(() => {
        const scrollTop = window.scrollY;
        const docHeight = document.documentElement.scrollHeight - window.innerHeight;
        if (docHeight <= 0) return;
        
        const percent = Math.round((scrollTop / docHeight) * 100);
        [25, 50, 75, 100].forEach(depth => {
            if (percent >= depth && !markedDepths.has(depth)) {
                markedDepths.add(depth);
                sendTelemetry("scroll", { depth_percentage: depth });
            }
        });
    }, 200));

    function throttle(func, limit) {
        let inThrottle;
        return function() {
            const args = arguments, context = this;
            if (!inThrottle) {
                func.apply(context, args);
                inThrottle = true;
                setTimeout(() => inThrottle = false, limit);
            }
        }
    }

    // ── INTERACTIVE EVENT SURFACE REGISTRY ──────────────────────────────
    window.TravelAnalytics = {
        trackClick: function (buttonId, visualLabel) {
            const parentId = document.getElementById(buttonId)?.closest("section")?.getAttribute("id") || "global";
            sendTelemetry("button_click", {
                element_id: buttonId,
                element_text: visualLabel,
                enclosing_section: parentId
            });
        }
    };

    if (document.readyState === "complete") {
        sendTelemetry("page_view"); initSectionObserver();
    } else {
        window.addEventListener("load", () => { sendTelemetry("page_view"); initSectionObserver(); });
    }
})();