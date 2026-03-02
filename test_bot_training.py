"""
Bot Training & Prompt Optimization Script
Testuje AI odpovede na rôzne scenáre a vylepšuje prompt
"""
import os
import sys
import django
from datetime import datetime, timedelta
import json

# Setup Django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from apps.ai_agent.groq_service import groq_ai

# 🎯 TEST SCENARIOS - Typické používateľské príkazy
TEST_SCENARIOS = [
    # ⏰ ČASOVÉ PLÁNOVANIE
    {
        "input": "Naplánuj príspevok na 15:30",
        "expected": {
            "intent": "schedule_post",
            "scheduled_time": "15:30",
            "requires_photo": True
        },
        "category": "time_scheduling"
    },
    {
        "input": "Daj to von o 17:00",
        "expected": {
            "intent": "schedule_post",
            "scheduled_time": "17:00",
            "requires_photo": True
        },
        "category": "time_scheduling"
    },
    {
        "input": "Postni to zajtra o 10:00",
        "expected": {
            "intent": "schedule_post",
            "scheduled_time": "zajtra 10:00",
            "requires_photo": True
        },
        "category": "time_scheduling"
    },
    {
        "input": "Za 15 minút",
        "expected": {
            "intent": "schedule_post",
            "scheduled_time": "+15 minút",
            "requires_photo": True
        },
        "category": "time_scheduling"
    },
    {
        "input": "O hodinu daj to tam",
        "expected": {
            "intent": "schedule_post",
            "scheduled_time": "+60 minút",
            "requires_photo": True
        },
        "category": "time_scheduling"
    },
    
    # 📝 CAPTION GENERATION
    {
        "input": "Naplánuj na 16:00, popis: Krásny deň v prírode",
        "expected": {
            "intent": "schedule_post",
            "scheduled_time": "16:00",
            "caption": "Krásny deň v prírode",
            "requires_photo": True
        },
        "category": "time_and_caption"
    },
    {
        "input": "Postni fotku s textom Ahoj svet o 18:00",
        "expected": {
            "intent": "schedule_post",
            "scheduled_time": "18:00",
            "caption": "Ahoj svet",
            "requires_photo": True
        },
        "category": "time_and_caption"
    },
    {
        "input": "Vymysli popis pre fotku z dovolenky, postni o 20:00",
        "expected": {
            "intent": "schedule_post",
            "scheduled_time": "20:00",
            "caption_needed": True,
            "requires_photo": True
        },
        "category": "time_and_caption"
    },
    
    # 🚀 OKAMŽITÉ POSTOVANIE
    {
        "input": "Postni to hneď",
        "expected": {
            "intent": "post_to_instagram",
            "requires_photo": True
        },
        "category": "immediate_post"
    },
    {
        "input": "Daj to von teraz",
        "expected": {
            "intent": "post_to_instagram",
            "requires_photo": True
        },
        "category": "immediate_post"
    },
    
    # 📊 INFO POŽIADAVKY
    {
        "input": "Aké mám naplánované príspevky?",
        "expected": {
            "intent": "list_scheduled",
            "requires_photo": False
        },
        "category": "info_request"
    },
    {
        "input": "Koľko followerov mám?",
        "expected": {
            "intent": "get_instagram_stats",
            "requires_photo": False
        },
        "category": "info_request"
    },
    
    # 🗑️ CANCEL/DELETE
    {
        "input": "Zruš posledný príspevok",
        "expected": {
            "intent": "cancel_scheduled",
            "requires_photo": False
        },
        "category": "cancel_action"
    },
]


class PromptOptimizer:
    """Testuje a optimalizuje AI prompt"""
    
    def __init__(self):
        self.results = []
        self.failed_cases = []
        
    def test_scenario(self, scenario):
        """Testuje jeden scenár"""
        print(f"\n📋 Test: {scenario['input']}")
        
        try:
            result = groq_ai.process_voice_command(scenario['input'])
            
            # Kontrola výsledkov
            passed = self.validate_result(result, scenario['expected'])
            
            self.results.append({
                'scenario': scenario,
                'result': result,
                'passed': passed
            })
            
            if passed:
                print(f"✅ PASS")
            else:
                print(f"❌ FAIL")
                print(f"   Expected: {scenario['expected']}")
                print(f"   Got: {result}")
                self.failed_cases.append({
                    'input': scenario['input'],
                    'expected': scenario['expected'],
                    'got': result
                })
                
            return passed
            
        except Exception as e:
            print(f"💥 ERROR: {e}")
            self.results.append({
                'scenario': scenario,
                'error': str(e),
                'passed': False
            })
            return False
    
    def validate_result(self, result, expected):
        """Validuje či výsledok zodpovedá očakávaniu"""
        if not result:
            return False
            
        # Kontrola intent
        if 'intent' in expected:
            if result.get('intent') != expected['intent']:
                return False
        
        # Kontrola scheduled_time
        if 'scheduled_time' in expected:
            if not result.get('scheduled_time'):
                return False
        
        # Kontrola caption
        if 'caption' in expected:
            if expected['caption'] not in result.get('caption', ''):
                return False
        
        # Kontrola requires_photo
        if 'requires_photo' in expected:
            if result.get('requires_photo') != expected['requires_photo']:
                return False
                
        return True
    
    def run_all_tests(self):
        """Spustí všetky testy"""
        print("=" * 60)
        print("🤖 BOT TRAINING - Testujem AI odpovede")
        print("=" * 60)
        
        total = len(TEST_SCENARIOS)
        passed = 0
        
        for scenario in TEST_SCENARIOS:
            if self.test_scenario(scenario):
                passed += 1
        
        # REPORT
        print("\n" + "=" * 60)
        print("📊 VÝSLEDKY")
        print("=" * 60)
        print(f"✅ Úspešné: {passed}/{total} ({passed/total*100:.1f}%)")
        print(f"❌ Zlyhané: {total-passed}/{total}")
        
        if self.failed_cases:
            print("\n" + "=" * 60)
            print("💡 ZLYHANÉ PRÍPADY - Pridaj do promptu:")
            print("=" * 60)
            
            for case in self.failed_cases:
                print(f"\n❌ Input: \"{case['input']}\"")
                print(f"   Očakával som: {case['expected']}")
                print(f"   Dostal som: {case['got']}")
                
                # Generuj few-shot example
                print(f"\n   📝 Pridaj do promptu:")
                print(f"   User: \"{case['input']}\"")
                print(f"   Bot: {json.dumps(case['expected'], ensure_ascii=False, indent=6)}")
        
        # Kategórie
        print("\n" + "=" * 60)
        print("📈 ROZDELENIE PODĽA KATEGÓRIÍ")
        print("=" * 60)
        
        categories = {}
        for r in self.results:
            cat = r['scenario']['category']
            if cat not in categories:
                categories[cat] = {'total': 0, 'passed': 0}
            categories[cat]['total'] += 1
            if r['passed']:
                categories[cat]['passed'] += 1
        
        for cat, stats in categories.items():
            pct = stats['passed'] / stats['total'] * 100
            icon = "✅" if pct == 100 else "⚠️" if pct >= 70 else "❌"
            print(f"{icon} {cat:20s}: {stats['passed']}/{stats['total']} ({pct:.0f}%)")
        
        return passed / total
    
    def generate_improved_examples(self):
        """Vygeneruje vylepšené príklady pre prompt na základe zlyhaných testov"""
        if not self.failed_cases:
            print("\n✅ Žiadne zlyhané testy - prompt je dostatočne dobrý!")
            return
        
        print("\n" + "=" * 60)
        print("🔧 GENERUJEM VYLEPŠENÉ PRÍKLADY")
        print("=" * 60)
        
        examples = []
        
        for case in self.failed_cases:
            example = {
                "user": case['input'],
                "assistant": case['expected']
            }
            examples.append(example)
        
        print("\n📝 Pridaj tieto príklady do apps/ai_agent/groq_service.py:")
        print("\n```python")
        print("# VYLEPŠENÉ PRÍKLADY z testovania")
        for i, ex in enumerate(examples, 1):
            print(f"\n# Príklad {i}")
            print(f"{{")
            print(f"    \"role\": \"user\",")
            print(f"    \"content\": \"{ex['user']}\"")
            print(f"}},")
            print(f"{{")
            print(f"    \"role\": \"assistant\",")
            print(f"    \"content\": {json.dumps(json.dumps(ex['assistant'], ensure_ascii=False))}")
            print(f"}},")
        print("```")


def main():
    """Main entry point"""
    optimizer = PromptOptimizer()
    
    # Spusti testy
    success_rate = optimizer.run_all_tests()
    
    # Ak je úspešnosť nízka, vygeneruj vylepšenia
    if success_rate < 0.8:  # Menej ako 80%
        print("\n⚠️  Úspešnosť pod 80% - generujem vylepšenia...")
        optimizer.generate_improved_examples()
    else:
        print("\n✅ Úspešnosť nad 80% - prompt je dobrý!")
    
    print("\n" + "=" * 60)
    print(f"🎯 FINÁLNE SKÓRE: {success_rate*100:.1f}%")
    print("=" * 60)


if __name__ == "__main__":
    main()
