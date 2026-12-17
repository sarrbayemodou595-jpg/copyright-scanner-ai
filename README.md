# Copyright Scanner AI

Plateforme intelligente de vérification et de correction des droits d'auteur pour les vidéos.

## Fonctionnalités

1. **Copyright Scanner** : Détection des contenus audio et vidéo protégés.
2. **Copyright Fixer** : Remplacement des extraits problématiques.
3. **Correction automatique ou manuelle** :
   - **Mode automatique** : Détecte les contenus protégés, propose des musiques autorisées, remplace les séquences vidéo non autorisées et génère une nouvelle vidéo.
   - **Mode manuel** : L'utilisateur choisit la musique de remplacement, les images, les séquences à remplacer et les modifications à appliquer.
4. **Copyright Report** : Rapport détaillé des détections et corrections effectuées.
5. **Exportation** : Téléchargement de la nouvelle vidéo prête à être publiée.

## Architecture du projet

```text
copyright-scanner-ai/
├── frontend/          # Interface web (upload, choix Auto/Manuel, rapport)
├── backend/           # API Python (FastAPI)
│   ├── scanner/       # Détection audio & vidéo
│   ├── fixer/         # Remplacement auto/manuel (FFmpeg)
│   ├── reports/       # Génération du Copyright Report
│   └── export/        # Exportation vidéo
└── README.md


---

### 2. Le fichier `frontend/index.html`
Clique sur les trois petits points **`...`** → **Create new file**, nomme-le `frontend/index.html`, colle le code ci-dessous et valide.

```html
<!DOCTYPE html>
<html lang="fr">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Copyright Scanner AI</title>
  <style>
    * { box-sizing: border-box; font-family: system-ui, -apple-system, sans-serif; }
    body { margin: 0; background: #0f172a; color: #f8fafc; padding: 20px; }
    .container { max-width: 720px; margin: 0 auto; }
    header { text-align: center; margin-bottom: 24px; }
    header h1 { margin: 0 0 8px; color: #38bdf8; }
    header p { margin: 0; color: #94a3b8; }
    .card { background: #1e293b; border-radius: 12px; padding: 20px; margin-bottom: 16px; border: 1px solid #334155; }
    .card h2 { margin-top: 0; font-size: 1.1rem; color: #e2e8f0; }
    input[type="file"], select, button {
      width: 100%; padding: 12px; border-radius: 8px; border: 1px solid #475569;
      background: #0f172a; color: #f8fafc; margin-top: 8px; font-size: 1rem;
    }
    button { background: #0284c7; border: none; font-weight: 600; cursor: pointer; margin-top: 12px; }
    button:hover { background: #0369a1; }
    .modes { display: flex; gap: 10px; margin-top: 8px; }
    .mode-btn {
      flex: 1; padding: 12px; border-radius: 8px; border: 1px solid #475569;
      background: #0f172a; color: #cbd5e1; cursor: pointer; font-weight: 600;
    }
    .mode-btn.active { background: #0284c7; border-color: #38bdf8; color: #fff; }
    .hidden { display: none; }
    .report-item { padding: 10px; border-radius: 8px; background: #0f172a; margin-top: 8px; border-left: 4px solid #f59e0b; }
    .report-item.ok { border-left-color: #22c55e; }
  </style>
</head>
<body>
  <div class="container">
    <header>
      <h1>Copyright Scanner AI</h1>
      <p>Plateforme intelligente de vérification et de correction</p>
    </header>

    <!-- 1. Scanner -->
    <div class="card">
      <h2>1. Copyright Scanner</h2>
      <input type="file" id="videoInput" accept="video/*" />
      <button id="scanBtn">Analyser la vidéo</button>
    </div>

    <!-- 2 & 3. Mode de correction -->
    <div class="card hidden" id="modeSection">
      <h2>2. Mode de correction</h2>
      <div class="modes">
        <button class="mode-btn active" id="autoModeBtn">Mode Automatique</button>
        <button class="mode-btn" id="manualModeBtn">Mode Manuel</button>
      </div>

      <div id="autoOptions" style="margin-top: 12px;">
        <p style="color:#94a3b8; margin:0;">L'IA détecte les contenus protégés, propose des musiques autorisées et remplace automatiquement les séquences non autorisées.</p>
      </div>

      <div id="manualOptions" class="hidden" style="margin-top: 12px;">
        <label>Musique de remplacement :</label>
        <select id="musicSelect">
          <option value="none">Conserver l'audio d'origine</option>
          <option value="chill">Ambiance Chill (Libre de droits)</option>
          <option value="corporate">Corporate Upbeat (Libre de droits)</option>
        </select>
        <label style="display:block; margin-top:10px;">Remplacer la séquence vidéo (00:15 - 00:30) :</label>
        <input type="file" id="replacementMedia" accept="image/*,video/*" />
      </div>

      <button id="fixBtn">Appliquer la correction</button>
    </div>

    <!-- 4. Report -->
    <div class="card hidden" id="reportSection">
      <h2>3. Copyright Report</h2>
      <div id="reportList"></div>
    </div>

    <!-- 5. Export -->
    <div class="card hidden" id="exportSection">
      <h2>4. Exportation</h2>
      <button id="exportBtn" style="background:#16a34a;">Exporter la nouvelle vidéo</button>
      <p id="exportStatus" style="color:#86efac; margin-bottom:0;"></p>
    </div>
  </div>

  <script>
    const scanBtn = document.getElementById('scanBtn');
    const modeSection = document.getElementById('modeSection');
    const reportSection = document.getElementById('reportSection');
    const exportSection = document.getElementById('exportSection');
    const reportList = document.getElementById('reportList');
    const autoModeBtn = document.getElementById('autoModeBtn');
    const manualModeBtn = document.getElementById('manualModeBtn');
    const autoOptions = document.getElementById('autoOptions');
    const manualOptions = document.getElementById('manualOptions');
    const fixBtn = document.getElementById('fixBtn');
    const exportBtn = document.getElementById('exportBtn');
    const exportStatus = document.getElementById('exportStatus');

    let currentMode = 'auto';

    autoModeBtn.addEventListener('click', () => {
      currentMode = 'auto';
      autoModeBtn.classList.add('active');
      manualModeBtn.classList.remove('active');
      autoOptions.classList.remove('hidden');
      manualOptions.classList.add('hidden');
    });

    manualModeBtn.addEventListener('click', () => {
      currentMode = 'manual';
      manualModeBtn.classList.add('active');
      autoModeBtn.classList.remove('active');
      manualOptions.classList.remove('hidden');
      autoOptions.classList.add('hidden');
    });

    scanBtn.addEventListener('click', () => {
      const file = document.getElementById('videoInput').files[0];
      if (!file) {
        alert('Veuillez sélectionner une vidéo d’abord.');
        return;
      }
      reportList.innerHTML = `
        <div class="report-item">⚠️ <strong>Audio (00:10 - 00:45)</strong> : Musique protégée détectée (simulation).</div>
        <div class="report-item">⚠️ <strong>Vidéo (00:15 - 00:30)</strong> : Séquence potentiellement soumise à droits d'auteur (simulation).</div>
      `;
      modeSection.classList.remove('hidden');
      reportSection.classList.remove('hidden');
      exportSection.classList.add('hidden');
      exportStatus.textContent = '';
    });

    fixBtn.addEventListener('click', () => {
      const music = document.getElementById('musicSelect').value;
      if (currentMode === 'auto') {
        reportList.innerHTML = `
          <div class="report-item ok">✅ <strong>Audio corrigé</strong> : Remplacé automatiquement par une piste libre de droits.</div>
          <div class="report-item ok">✅ <strong>Vidéo corrigée</strong> : Séquence 00:15 - 00:30 remplacée automatiquement.</div>
        `;
      } else {
        reportList.innerHTML = `
          <div class="report-item ok">✅ <strong>Mode manuel appliqué</strong> : Musique choisie (${music}) et média de remplacement prêts.</div>
        `;
      }
      exportSection.classList.remove('hidden');
    });

    exportBtn.addEventListener('click', () => {
      exportStatus.textContent = 'Prêt : le backend Python + FFmpeg générera le fichier final ici.';
    });
  </script>
</body>
</html>
