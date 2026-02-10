/* global app */

/**
 * Front‑end logic for the social media aggregator.
 * Automatically refreshes posts every 60 seconds, supports language
 * toggles for Burmese translations, and provides forms for adding and
 * deleting sources.
 */

class NewsFeedApp {
    constructor() {
        this.currentPage = 1;
        this.init();
    }

    init() {
        this.loadPosts();
        this.loadSources();
        this.setupEventListeners();
        this.startAutoRefresh();
    }

    setupEventListeners() {
        // Add source form
        document.getElementById('addSourceForm').addEventListener('submit', (e) => {
            e.preventDefault();
            this.addSource();
        });

        // Test scraper form
        document.getElementById('testScraperForm').addEventListener('submit', (e) => {
            e.preventDefault();
            this.testScraper();
        });

        // Pagination controls
        document.getElementById('prevPage').addEventListener('click', () => {
            if (this.currentPage > 1) {
                this.currentPage--;
                this.loadPosts();
            }
        });

        document.getElementById('nextPage').addEventListener('click', () => {
            this.currentPage++;
            this.loadPosts();
        });
    }

    startAutoRefresh() {
        // Refresh posts every 60 seconds without reloading the page
        if (this.autoRefreshInterval) {
            clearInterval(this.autoRefreshInterval);
        }
        this.autoRefreshInterval = setInterval(() => {
            this.loadPosts();
        }, 60000);
    }

    async loadPosts() {
        const container = document.getElementById('postsContainer');
        container.innerHTML = `
            <div class="loading">
                <div class="spinner"></div>
                <p>Loading posts...</p>
            </div>
        `;

        try {
            const response = await fetch(`/api/posts?page=${this.currentPage}`);
            const data = await response.json();

            if (data.posts && data.posts.length > 0) {
                this.renderPosts(data.posts);
                this.updatePagination(data);
            } else {
                container.innerHTML = `
                    <div class="loading">
                        <p>No posts found. Add some sources and wait for the scraper to run.</p>
                        <p>Try testing the Facebook scraper first to make sure it works.</p>
                    </div>
                `;
            }
        } catch (error) {
            container.innerHTML = `
                <div class="loading">
                    <p>Error loading posts: ${error.message}</p>
                </div>
            `;
        }
    }

    renderPosts(posts) {
        const container = document.getElementById('postsContainer');
        container.innerHTML = '';
        posts.forEach(post => {
            const postElement = this.createPostElement(post);
            container.appendChild(postElement);
        });
    }

    createPostElement(post) {
        const div = document.createElement('div');
        div.className = 'post-card';

        // Header with platform badge and timestamp
        const pubDate = post.published_at ? new Date(post.published_at) : new Date();
        const headerHtml = `
            <div class="post-header">
                <span class="platform-badge platform-${post.platform}">${post.platform.toUpperCase()}</span>
                <span class="post-date">${pubDate.toLocaleDateString()} • ${pubDate.toLocaleTimeString()}</span>
            </div>
        `;

        // Optional image
        const imageHtml = post.image_url
            ? `<div class="post-image"><img src="${post.image_url}" alt="post image" loading="lazy" /></div>`
            : '';

        // Title and body in English and Burmese
        const titleHtml = `
            <h3 class="post-title">
                <span class="lang-en">${this.escapeHtml(post.title)}</span>
                <span class="lang-mm" style="display:none;">${this.escapeHtml(post.translated_title || '')}</span>
            </h3>
        `;
        const bodyHtml = `
            <div class="post-body">
                <div class="post-source"><strong>Source:</strong> ${this.escapeHtml(post.source_name)}</div>
                <div class="post-text lang-en">${this.escapeHtml(post.text)}</div>
                <div class="post-text lang-mm" style="display:none;">${this.escapeHtml(post.translated_text || '')}</div>
            </div>
        `;

        // Language toggle and original link
        const toggleHtml = `
            <div class="lang-toggle">
                <button class="lang-btn" data-lang="en">English</button> |
                <button class="lang-btn" data-lang="mm">Burmese</button>
            </div>
        `;
        const linkHtml = `<a href="${post.permalink}" class="post-link" target="_blank" rel="noopener">🔗 View Original Post</a>`;

        div.innerHTML = headerHtml + imageHtml + toggleHtml + titleHtml + bodyHtml + linkHtml;

        // Attach language toggle handler
        const buttons = div.querySelectorAll('.lang-btn');
        buttons.forEach(btn => {
            btn.addEventListener('click', () => {
                const lang = btn.getAttribute('data-lang');
                this.switchLanguage(div, lang);
            });
        });

        return div;
    }

    switchLanguage(postElement, lang) {
        // Toggle visibility of English/Burmese elements
        const enElems = postElement.querySelectorAll('.lang-en');
        const mmElems = postElement.querySelectorAll('.lang-mm');
        enElems.forEach(el => {
            el.style.display = lang === 'en' ? '' : 'none';
        });
        mmElems.forEach(el => {
            el.style.display = lang === 'mm' ? '' : 'none';
        });
        // Highlight active button
        const btns = postElement.querySelectorAll('.lang-btn');
        btns.forEach(btn => {
            if (btn.getAttribute('data-lang') === lang) {
                btn.classList.add('active');
            } else {
                btn.classList.remove('active');
            }
        });
    }

    updatePagination(data) {
        const prevBtn = document.getElementById('prevPage');
        const nextBtn = document.getElementById('nextPage');
        const pageInfo = document.getElementById('pageInfo');
        const paginationInfo = document.getElementById('paginationInfo');

        prevBtn.disabled = this.currentPage <= 1;
        nextBtn.disabled = this.currentPage >= data.pages;

        pageInfo.textContent = `Page ${this.currentPage} of ${data.pages}`;
        paginationInfo.textContent = `Showing ${data.posts.length} of ${data.total} posts`;
    }

    // --- Source management ---
    async loadSources() {
        const container = document.getElementById('sourcesList');
        try {
            const response = await fetch('/api/sources');
            const sources = await response.json();
            this.renderSources(sources);
        } catch (error) {
            container.innerHTML = `<p class="message-error">Error loading sources: ${error.message}</p>`;
        }
    }

    renderSources(sources) {
        const container = document.getElementById('sourcesList');
        container.innerHTML = '';
        let hasSources = false;
        ['facebook', 'telegram', 'twitter'].forEach(platform => {
            if (Array.isArray(sources[platform]) && sources[platform].length > 0) {
                hasSources = true;
                sources[platform].forEach(src => {
                    const elem = this.createSourceElement(src);
                    container.appendChild(elem);
                });
            }
        });
        if (!hasSources) {
            container.innerHTML = '<p>No sources added yet. Add a Facebook page to get started.</p>';
        }
    }

    createSourceElement(source) {
        const div = document.createElement('div');
        div.className = 'source-item';
        div.innerHTML = `
            <div class="source-info">
                <div class="source-platform">${source.platform}</div>
                <div class="source-url">${source.name || source.url}</div>
            </div>
            <button class="delete-btn" onclick="app.deleteSource(${source.id})">🗑️</button>
        `;
        return div;
    }

    async addSource() {
        const form = document.getElementById('addSourceForm');
        const data = {
            platform: document.getElementById('platform').value,
            url:      document.getElementById('url').value,
            name:     document.getElementById('name').value,
        };
        try {
            const response = await fetch('/api/sources', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(data),
            });
            if (response.ok) {
                form.reset();
                this.loadSources();
                this.showMessage('Source added successfully!', 'success');
            } else {
                const err = await response.json();
                this.showMessage(err.error || 'Failed to add source', 'error');
            }
        } catch (error) {
            this.showMessage('Error adding source: ' + error.message, 'error');
        }
    }

    async deleteSource(sourceId) {
        if (!confirm('Are you sure you want to delete this source?')) {
            return;
        }
        try {
            const response = await fetch(`/api/sources/${sourceId}`, { method: 'DELETE' });
            if (response.ok) {
                this.loadSources();
                this.showMessage('Source deleted successfully!', 'success');
            } else {
                this.showMessage('Failed to delete source', 'error');
            }
        } catch (error) {
            this.showMessage('Error deleting source: ' + error.message, 'error');
        }
    }

    // --- Test scraper endpoint ---
    async testScraper() {
        const form = document.getElementById('testScraperForm');
        const resultsDiv = document.getElementById('testResults');
        const btn = form.querySelector('button[type="submit"]');

        const data = {
            url:   document.getElementById('testUrl').value,
            limit: parseInt(document.getElementById('limit').value, 10),
        };
        btn.disabled = true;
        btn.innerHTML = '⏳ Testing...';
        resultsDiv.innerHTML = `
            <div class="loading">
                <div class="spinner"></div>
                <p>Testing Facebook scraper... This may take a moment.</p>
            </div>
        `;
        try {
            const response = await fetch('/api/scrape/facebook', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(data),
            });
            const result = await response.json();
            if (result.success) {
                resultsDiv.innerHTML = `
                    <div class="message-success">
                        ✅ Successfully scraped ${result.count} posts from Facebook!
                    </div>
                    ${result.posts.map((p, idx) => `
                        <div class="test-result-item">
                            <strong>#${idx + 1}: ${this.escapeHtml(p.title)}</strong><br>
                            <small>Posted: ${new Date(p.published_at).toLocaleString()}</small><br>
                            <a href="${p.permalink}" target="_blank" style="color: var(--accent-primary);">View Original Post</a>
                        </div>
                    `).join('')}
                `;
                this.showMessage(`Successfully scraped ${result.count} posts!`, 'success');
            } else {
                resultsDiv.innerHTML = `
                    <div class="message-error">❌ Scraping failed: ${result.error}</div>
                    <div style="margin-top: 1rem; padding: 1rem; background: var(--bg-tertiary); border-radius: 6px;">
                        <strong>Troubleshooting tips:</strong>
                        <ul style="margin-top: 0.5rem; padding-left: 1.5rem;">
                            <li>Make sure the Facebook page URL is correct and public</li>
                            <li>Check that your Facebook cookies are valid in instance/config.json</li>
                            <li>Try with a smaller post limit (1-2 posts)</li>
                            <li>Ensure Playwright and its browser are installed</li>
                        </ul>
                    </div>
                `;
            }
        } catch (error) {
            resultsDiv.innerHTML = `
                <div class="message-error">
                    ❌ Network error: ${error.message}
                </div>
            `;
        } finally {
            btn.disabled = false;
            btn.innerHTML = '🧪 Test Scraper';
        }
    }

    showMessage(msg, type) {
        // Create toast message
        const toast = document.createElement('div');
        toast.style.cssText = `
            position: fixed;
            top: 20px;
            right: 20px;
            padding: 1rem 1.5rem;
            border-radius: 8px;
            color: white;
            z-index: 10000;
            animation: slideInRight 0.3s ease;
            font-weight: 500;
            box-shadow: 0 10px 25px rgba(0, 0, 0, 0.3);
        `;
        if (type === 'success') {
            toast.style.background = 'var(--success)';
            toast.style.borderLeft = '4px solid #0d9c6b';
        } else {
            toast.style.background = 'var(--error)';
            toast.style.borderLeft = '4px solid #dc2626';
        }
        toast.textContent = msg;
        document.body.appendChild(toast);
        setTimeout(() => {
            toast.style.animation = 'slideInRight 0.3s ease reverse';
            setTimeout(() => {
                if (toast.parentNode) toast.parentNode.removeChild(toast);
            }, 300);
        }, 4000);
    }

    escapeHtml(str) {
        return str
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#039;");
    }
}

// Expose the app globally so inline onclick handlers can call methods
window.app = new NewsFeedApp();
