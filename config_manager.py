"""
CONFIG MANAGER
===============
Zarządza konfiguracją i pamięcią lokalną aplikacji.
- Zapamiętuje API keys
- Przechowuje historię ocen
- Zarządza Idea Vault
- Tracking accuracy
"""

import json
import os
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict
import hashlib


# Ścieżki do plików konfiguracyjnych
CONFIG_DIR = Path("./app_data")
CONFIG_FILE = CONFIG_DIR / "config.json"
HISTORY_FILE = CONFIG_DIR / "evaluation_history.json"
IDEA_VAULT_FILE = CONFIG_DIR / "idea_vault.json"
TRACKING_FILE = CONFIG_DIR / "tracking_accuracy.json"
TREND_ALERTS_FILE = CONFIG_DIR / "trend_alerts.json"


def ensure_config_dir():
    """Tworzy folder konfiguracyjny jeśli nie istnieje"""
    CONFIG_DIR.mkdir(exist_ok=True)


# =============================================================================
# KONFIGURACJA APLIKACJI
# =============================================================================

class AppConfig:
    """Zarządza konfiguracją aplikacji"""
    
    DEFAULT_CONFIG = {
        "openai_api_key": "",
        "youtube_credentials_path": "",
        "auto_sync_on_start": False,
        "dark_mode": True,
        "default_judges": 2,
        "default_topn": 5,
        "default_optimize_variants": False,
        "channel_id": "",
        "last_sync": None,
    }
    
    def __init__(self):
        ensure_config_dir()
        self.config = self._load()
    
    def _load(self) -> Dict:
        """Ładuje konfigurację z pliku"""
        if CONFIG_FILE.exists():
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                    # Merge z defaults (dla nowych kluczy)
                    return {**self.DEFAULT_CONFIG, **saved}
            except:
                pass
        return self.DEFAULT_CONFIG.copy()
    
    def save(self):
        """Zapisuje konfigurację do pliku"""
        ensure_config_dir()
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(self.config, f, indent=2, ensure_ascii=False)
    
    def get(self, key: str, default=None):
        """Pobiera wartość konfiguracji"""
        return self.config.get(key, default)
    
    def set(self, key: str, value: Any):
        """Ustawia wartość i zapisuje"""
        self.config[key] = value
        self.save()
    
    def get_api_key(self) -> str:
        """Pobiera OpenAI API key"""
        return self.config.get("openai_api_key", "")
    
    def set_api_key(self, key: str):
        """Zapisuje OpenAI API key"""
        self.set("openai_api_key", key)


# =============================================================================
# HISTORIA OCEN
# =============================================================================

class EvaluationHistory:
    """Zarządza historią wszystkich ocen"""
    
    def __init__(self):
        ensure_config_dir()
        self.history = self._load()
    
    def _load(self) -> List[Dict]:
        """Ładuje historię z pliku"""
        if HISTORY_FILE.exists():
            try:
                with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except:
                pass
        return []
    
    def save(self):
        """Zapisuje historię do pliku"""
        ensure_config_dir()
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(self.history, f, indent=2, ensure_ascii=False, default=str)
    
    def add(self, evaluation: Dict):
        """Dodaje ocenę do historii"""
        # Dodaj timestamp i ID
        entry = {
            "id": hashlib.md5(f"{evaluation.get('title', '')}{datetime.now().isoformat()}".encode()).hexdigest()[:8],
            "timestamp": datetime.now().isoformat(),
            "title": evaluation.get("title", ""),
            "promise": evaluation.get("promise", ""),
            "final_score": evaluation.get("final_score", 0),
            "final_score_with_bonus": evaluation.get("final_score_with_bonus", evaluation.get("final_score", 0)),
            "final_verdict": evaluation.get("final_verdict", ""),
            "data_score": evaluation.get("data_score", 0),
            "llm_score": evaluation.get("llm_score", 0),
            "risk_penalty": evaluation.get("risk_penalty", 0),
            "risk_flags": evaluation.get("risk_flags", []),
            "advanced_bonus": evaluation.get("advanced_bonus", 0),
            "dimensions": evaluation.get("dimensions", {}),
            "improvements": evaluation.get("improvements", []),
            "title_variants": evaluation.get("title_variants", []),
            "promise_variants": evaluation.get("promise_variants", []),
            "why": evaluation.get("why", ""),
            "suggested_hook_angle": evaluation.get("suggested_hook_angle", ""),
            "target_emotion": evaluation.get("target_emotion", ""),
            "predicted_metrics": evaluation.get("predicted_metrics", {}),
            "advanced_insights": evaluation.get("advanced_insights", {}),
            # Tracking - do uzupełnienia po publikacji
            "published": False,
            "actual_views": None,
            "actual_retention": None,
            "prediction_accuracy": None,
        }
        
        self.history.insert(0, entry)  # Najnowsze na górze
        self.save()
        return entry["id"]
    
    def get_all(self) -> List[Dict]:
        """Zwraca całą historię"""
        return self.history
    
    def get_recent(self, n: int = 20) -> List[Dict]:
        """Zwraca ostatnie N ocen"""
        return self.history[:n]
    
    def get_by_id(self, eval_id: str) -> Optional[Dict]:
        """Pobiera ocenę po ID"""
        for entry in self.history:
            if entry.get("id") == eval_id:
                return entry
        return None
    
    def update_tracking(self, eval_id: str, actual_views: int, actual_retention: float = None):
        """Aktualizuje dane po publikacji"""
        for entry in self.history:
            if entry.get("id") == eval_id:
                entry["published"] = True
                entry["actual_views"] = actual_views
                entry["actual_retention"] = actual_retention
                
                # Oblicz accuracy
                predicted = entry.get("predicted_metrics", {})
                pred_views = predicted.get("views_estimate", 0)
                if pred_views and actual_views:
                    # Accuracy jako % różnicy
                    diff = abs(pred_views - actual_views) / max(pred_views, actual_views)
                    entry["prediction_accuracy"] = round((1 - diff) * 100, 1)
                
                self.save()
                return True
        return False
    
    def get_tracking_stats(self) -> Dict:
        """Statystyki accuracy predykcji"""
        published = [e for e in self.history if e.get("published")]
        
        if not published:
            return {"total": 0, "message": "Brak opublikowanych filmów z tracking"}
        
        accuracies = [e["prediction_accuracy"] for e in published if e.get("prediction_accuracy")]
        
        # Analiza PASS vs FAIL
        pass_correct = sum(1 for e in published 
                          if e.get("final_verdict") == "PASS" 
                          and e.get("actual_views", 0) > 50000)
        fail_correct = sum(1 for e in published 
                          if e.get("final_verdict") == "FAIL" 
                          and e.get("actual_views", 0) < 20000)
        
        pass_total = sum(1 for e in published if e.get("final_verdict") == "PASS")
        fail_total = sum(1 for e in published if e.get("final_verdict") == "FAIL")
        
        return {
            "total_tracked": len(published),
            "avg_accuracy": round(sum(accuracies) / len(accuracies), 1) if accuracies else 0,
            "pass_accuracy": round(pass_correct / pass_total * 100, 1) if pass_total else 0,
            "fail_accuracy": round(fail_correct / fail_total * 100, 1) if fail_total else 0,
            "published_entries": published
        }
    
    def search(self, query: str) -> List[Dict]:
        """Wyszukuje w historii"""
        query = query.lower()
        return [
            e for e in self.history 
            if query in e.get("title", "").lower() 
            or query in e.get("promise", "").lower()
        ]
    
    def export_to_csv(self) -> str:
        """Eksportuje historię do CSV"""
        import csv
        import io
        
        output = io.StringIO()
        if not self.history:
            return ""
        
        fieldnames = ["timestamp", "title", "promise", "final_score", "final_verdict", 
                      "data_score", "llm_score", "risk_penalty", "advanced_bonus",
                      "published", "actual_views", "prediction_accuracy"]
        
        writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(self.history)
        
        return output.getvalue()


# =============================================================================
# IDEA VAULT
# =============================================================================

class IdeaVault:
    """Przechowuje pomysły na później"""
    
    def __init__(self):
        ensure_config_dir()
        self.ideas = self._load()
    
    def _load(self) -> List[Dict]:
        """Ładuje vault z pliku"""
        if IDEA_VAULT_FILE.exists():
            try:
                with open(IDEA_VAULT_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except:
                pass
        return []
    
    def save(self):
        """Zapisuje vault do pliku"""
        ensure_config_dir()
        with open(IDEA_VAULT_FILE, "w", encoding="utf-8") as f:
            json.dump(self.ideas, f, indent=2, ensure_ascii=False)
    
    def add(self, title: str, promise: str = "", score: int = 0, 
            reason: str = "", tags: List[str] = None, remind_when: str = None):
        """Dodaje pomysł do vault"""
        idea = {
            "id": hashlib.md5(f"{title}{datetime.now().isoformat()}".encode()).hexdigest()[:8],
            "added": datetime.now().isoformat(),
            "title": title,
            "promise": promise,
            "score": score,
            "reason": reason,  # Dlaczego zapisany na później
            "tags": tags or [],
            "remind_when": remind_when,  # "trending", "30_days", "season_winter" etc.
            "status": "waiting",  # waiting, used, discarded
            "notes": "",
        }
        self.ideas.append(idea)
        self.save()
        return idea["id"]
    
    def get_all(self, status: str = None) -> List[Dict]:
        """Zwraca pomysły (opcjonalnie filtrowane)"""
        if status:
            return [i for i in self.ideas if i.get("status") == status]
        return self.ideas
    
    def update_status(self, idea_id: str, status: str, notes: str = None):
        """Aktualizuje status pomysłu"""
        for idea in self.ideas:
            if idea.get("id") == idea_id:
                idea["status"] = status
                if notes:
                    idea["notes"] = notes
                self.save()
                return True
        return False
    
    def remove(self, idea_id: str):
        """Usuwa pomysł"""
        self.ideas = [i for i in self.ideas if i.get("id") != idea_id]
        self.save()
    
    def check_reminders(self, trending_topics: List[str] = None) -> List[Dict]:
        """Sprawdza które pomysły powinny być przypomniane"""
        reminders = []
        
        for idea in self.ideas:
            if idea.get("status") != "waiting":
                continue
            
            remind = idea.get("remind_when", "")
            
            # Trending reminder
            if remind == "trending" and trending_topics:
                # Sprawdź czy któryś tag jest trending
                for tag in idea.get("tags", []):
                    if any(tag.lower() in t.lower() for t in trending_topics):
                        reminders.append({
                            **idea,
                            "reminder_reason": f"Temat '{tag}' zaczął trendować!"
                        })
                        break
            
            # Time-based reminder
            elif remind and remind.endswith("_days"):
                try:
                    days = int(remind.replace("_days", ""))
                    added = datetime.fromisoformat(idea["added"])
                    if (datetime.now() - added).days >= days:
                        reminders.append({
                            **idea,
                            "reminder_reason": f"Minęło {days} dni od zapisania"
                        })
                except:
                    pass
        
        return reminders


# =============================================================================
# TREND ALERTS
# =============================================================================

class TrendAlerts:
    """Zarządza alertami trendów"""
    
    def __init__(self):
        ensure_config_dir()
        self.alerts = self._load()
    
    def _load(self) -> List[Dict]:
        """Ładuje alerty z pliku"""
        if TREND_ALERTS_FILE.exists():
            try:
                with open(TREND_ALERTS_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except:
                pass
        return []
    
    def save(self):
        """Zapisuje alerty do pliku"""
        ensure_config_dir()
        with open(TREND_ALERTS_FILE, "w", encoding="utf-8") as f:
            json.dump(self.alerts, f, indent=2, ensure_ascii=False)
    
    def add_topic(self, topic: str, threshold: int = 50):
        """Dodaje temat do monitorowania"""
        if any(a["topic"].lower() == topic.lower() for a in self.alerts):
            return False  # Już istnieje
        
        alert = {
            "id": hashlib.md5(f"{topic}{datetime.now().isoformat()}".encode()).hexdigest()[:8],
            "topic": topic,
            "added": datetime.now().isoformat(),
            "threshold": threshold,  # Poziom interest do alertu
            "last_check": None,
            "last_value": None,
            "triggered": False,
            "history": [],
        }
        self.alerts.append(alert)
        self.save()
        return True
    
    def remove_topic(self, topic_id: str):
        """Usuwa temat z monitorowania"""
        self.alerts = [a for a in self.alerts if a.get("id") != topic_id]
        self.save()
    
    def get_all(self) -> List[Dict]:
        """Zwraca wszystkie monitorowane tematy"""
        return self.alerts
    
    def update_check(self, topic_id: str, current_value: int, is_trending: bool):
        """Aktualizuje wynik sprawdzenia"""
        for alert in self.alerts:
            if alert.get("id") == topic_id:
                alert["last_check"] = datetime.now().isoformat()
                alert["last_value"] = current_value
                alert["triggered"] = is_trending
                alert["history"].append({
                    "date": datetime.now().isoformat(),
                    "value": current_value
                })
                # Ogranicz historię do 30 punktów
                alert["history"] = alert["history"][-30:]
                self.save()
                return True
        return False
    
    def get_triggered(self) -> List[Dict]:
        """Zwraca tematy które aktualnie trendują"""
        return [a for a in self.alerts if a.get("triggered")]


# =============================================================================
# FUNKCJE POMOCNICZE
# =============================================================================

def generate_report(evaluation: Dict) -> str:
    """Generuje tekstowy raport do skopiowania"""
    report = []
    report.append("=" * 60)
    report.append("📊 RAPORT OCENY POMYSŁU NA FILM")
    report.append("=" * 60)
    report.append("")
    report.append(f"📅 Data: {evaluation.get('timestamp', datetime.now().isoformat())[:10]}")
    report.append("")
    report.append(f"📹 TYTUŁ: {evaluation.get('title', '')}")
    report.append(f"💬 OBIETNICA: {evaluation.get('promise', '')}")
    report.append("")
    report.append("-" * 60)
    report.append("WERDYKT")
    report.append("-" * 60)
    report.append(f"🎯 Wynik: {evaluation.get('final_score_with_bonus', evaluation.get('final_score', 0))}/100")
    report.append(f"📊 Werdykt: {evaluation.get('final_verdict', '')}")
    report.append("")
    report.append(f"   • Data Score (ML): {evaluation.get('data_score', 0)}")
    report.append(f"   • LLM Score: {evaluation.get('llm_score', 0)}")
    report.append(f"   • Kara za ryzyko: -{evaluation.get('risk_penalty', 0)}")
    report.append(f"   • Bonus z analiz: +{evaluation.get('advanced_bonus', 0)}")
    report.append("")
    report.append("-" * 60)
    report.append("DIAGNOZA")
    report.append("-" * 60)
    report.append(evaluation.get('why', ''))
    report.append("")
    
    # Ryzyka
    risks = evaluation.get('risk_flags', [])
    if risks:
        report.append(f"🚩 RYZYKA: {', '.join(risks)}")
        report.append("")
    
    # Wymiary
    dims = evaluation.get('dimensions', {})
    if dims:
        report.append("-" * 60)
        report.append("WYMIARY OCENY")
        report.append("-" * 60)
        for dim, val in dims.items():
            bar = "█" * int(val / 10) + "░" * (10 - int(val / 10))
            report.append(f"   {dim}: {bar} {val}/100")
        report.append("")
    
    # Ulepszenia
    improvements = evaluation.get('improvements', [])
    if improvements:
        report.append("-" * 60)
        report.append("CO POPRAWIĆ")
        report.append("-" * 60)
        for i, imp in enumerate(improvements, 1):
            report.append(f"   {i}. {imp}")
        report.append("")
    
    # Warianty tytułów
    title_variants = evaluation.get('title_variants', [])
    if title_variants:
        report.append("-" * 60)
        report.append("WARIANTY TYTUŁU")
        report.append("-" * 60)
        for var in title_variants:
            report.append(f"   • {var}")
        report.append("")
    
    # Warianty obietnic
    promise_variants = evaluation.get('promise_variants', [])
    if promise_variants:
        report.append("-" * 60)
        report.append("WARIANTY OBIETNICY")
        report.append("-" * 60)
        for var in promise_variants:
            report.append(f"   • {var}")
        report.append("")
    
    # Hook
    hook = evaluation.get('suggested_hook_angle', '')
    emotion = evaluation.get('target_emotion', '')
    if hook or emotion:
        report.append("-" * 60)
        report.append("HOOK")
        report.append("-" * 60)
        if hook:
            report.append(f"   Sugerowany kąt: {hook}")
        if emotion:
            report.append(f"   Docelowa emocja: {emotion}")
        report.append("")
    
    report.append("=" * 60)
    report.append("Wygenerowano przez YT Idea Evaluator Pro")
    report.append("=" * 60)
    
    return "\n".join(report)


# =============================================================================
# SINGLETON INSTANCES
# =============================================================================

_config = None
_history = None
_vault = None
_alerts = None


def get_config() -> AppConfig:
    global _config
    if _config is None:
        _config = AppConfig()
    return _config


def get_history() -> EvaluationHistory:
    global _history
    if _history is None:
        _history = EvaluationHistory()
    return _history


def get_vault() -> IdeaVault:
    global _vault
    if _vault is None:
        _vault = IdeaVault()
    return _vault


def get_alerts() -> TrendAlerts:
    global _alerts
    if _alerts is None:
        _alerts = TrendAlerts()
    return _alerts
