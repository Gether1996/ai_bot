"""
Quick Bot Test - testuje len predtým zlyhané scenáre
"""
import os
import sys
import django
import time

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from apps.ai_agent.groq_service import groq_ai

# 🎯 Len predtým ZLYHANÉ testy
FAILED_SCENARIOS = [
    {
        "input": "Aké mám naplánované príspevky?",
        "expected": {"intent": "list_scheduled"},
        "desc": "📊 Info - List scheduled"
    },
    {
        "input": "Koľko followerov mám?",
        "expected": {"intent": "get_instagram_stats"},
        "desc": "📊 Info - Stats"
    },
    {
        "input": "Zruš posledný príspevok",
        "expected": {"intent": "cancel_scheduled"},
        "desc": "🗑️ Cancel"
    },
]

print("=" * 60)
print("⚡ RÝCHLY TEST - Predtým zlyhané scenáre")
print("=" * 60)

passed = 0
total = len(FAILED_SCENARIOS)

for scenario in FAILED_SCENARIOS:
    print(f"\n📋 {scenario['desc']}")
    print(f"   Input: \"{scenario['input']}\"")
    
    try:
        result = groq_ai.process_voice_command(scenario['input'])
        expected_intent = scenario['expected']['intent']
        actual_intent = result.get('intent')
        
        if actual_intent == expected_intent:
            print(f"   ✅ PASS - Intent: {actual_intent}")
            passed += 1
        else:
            print(f"   ❌ FAIL")
            print(f"      Expected: {expected_intent}")
            print(f"      Got: {actual_intent}")
        
        # Rate limit protection
        time.sleep(2)
        
    except Exception as e:
        print(f"   💥 ERROR: {e}")

print("\n" + "=" * 60)
print("📊 VÝSLEDKY")
print("=" * 60)
print(f"✅ Úspešné: {passed}/{total} ({passed/total*100:.1f}%)")
print(f"❌ Zlyhané: {total-passed}/{total}")

if passed == total:
    print("\n🎉 PERFEKTNÉ! Všetky predtým zlyhané testy teraz fungujú!")
else:
    print(f"\n⚠️  Stále {total-passed} problémov - treba ďalej vylepšovať prompt")

print("=" * 60)
