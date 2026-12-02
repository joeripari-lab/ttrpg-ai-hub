# Dungeon Crawler Carl TTRPG — Stats & Combat Rules Reference

A working summary of how character stats and combat work in the *Dungeon Crawler Carl Roleplaying Game* (Renegade Game Studios, Core Rulebook). Page numbers refer to the Core Rulebook's printed page numbers, so you can check the full text. This is a paraphrased reference, not a substitute for the book.

Used by the app in two places: the **DCC Session 0** chat assistant reads this file, and the character sheet math follows the formulas in sections 1–3.

**The golden rule (p55, p59):** The GM never rolls a d20. Players roll everything, including dodging attacks. Mobs have fixed numbers that become the Difficulty of the players' rolls.

---

## 1. Stats

### The five core stats (p56)
| Stat | Covers | Also drives |
|---|---|---|
| **Strength (STR)** | Physical power, melee | Melee to-hit and damage |
| **Intelligence (INT)** | Smarts, knowledge | **Mana** (1 Mana per point of the Enhanced INT *score*) and most Spells |
| **Constitution (CON)** | Toughness, stamina | **Health** (each Health Bar slot is worth the CON mod) |
| **Dexterity (DEX)** | Agility, coordination | **Evade**, ranged to-hit |
| **Charisma (CHA)** | Presence, influence | Social skills, attracting viewers |

There is no Wisdom stat.

**Score vs. mod (p57):** The full name ("Intelligence") means the *score*. The abbreviation ("INT") means the *modifier*. Mods are what get added to rolls.

**Unenhanced vs. Enhanced (p57):**
- **Unenhanced:** base score plus Race, Class, stat potions, permanent transformations, and level-up stat points.
- **Enhanced:** Unenhanced plus gear, Spells, and Buffs.
- **The stat mod is always based on the Enhanced score** (p110).

### Stat mod table (Table 2 p57 / Table 20 p110)
| Enhanced score | Mod |
|---|---|
| 1–2 | +1 |
| 3–5 | +2 |
| 6–9 | +3 |
| 10–19 | +4 |
| 20–49 | +5 |
| 50–99 | +6 |
| 100–149 | +7 |
| 150–199 | +8 |
| 200–299 | +9 |
| 300+ | +10 |

### Starting stats (p109)
A typical new Human crawler has scores between 2 and 6. Pick one method:
- **Standard array:** assign 2, 3, 4, 5, 6 to the five stats, each number used once.
- **Random:** in order STR, INT, CON, DEX, CHA, roll 1d6 per stat and reroll any 1s. No swapping afterwards.

Write the same value in Unenhanced and Enhanced at creation.

---

## 2. Derived values (character sheet math)

| Value | Formula | Page |
|---|---|---|
| **Health Bar** | 10 slots; each slot's value = CON mod. Total Health = CON mod × 10 | p111 |
| **Mana (max)** | = Enhanced Intelligence *score* (not the mod) | p111 |
| **Evade** | Not a static number. An Evade Check = d20 + DEX mod (+ any Evade Buffs from gear or skills). The sheet's Evade box records that bonus | p110–111 |
| **Damage Resistance (DR)** | From armor (worn or natural), magic, and Buffs | p93 |
| **Move** | 20 ft per Move Action | p112 |
| **Step** | 10 ft, free with every Action taken in combat | p112 |
| **AI Favor** | Humans start with 1. Animal crawlers start with 0 (they spent it) | p112 |
| **Size** | Humans are Medium (4) | p112 |
| **Popularity** | Starts at none; gained later (Third Floor crawlers gain some) | p112, p279 |
| **Skill check bonus** | d20 + Skill Rank + Stat mod | p58 |
| **Attack to-hit** | d20 + Attack Skill Rank + Stat mod (melee usually STR, ranged DEX, spells INT) | p82–83 |

**Starting Spell (p111):** every crawler knows **Heal** (Interrupt, Mana cost 2, self only, heals 2 Health Bar slots).

**Hotlist (p111–112):** 10 slots. Spells, potions, scrolls, and swap weapons must be on the Hotlist to use quickly. Up to 999 copies of the same item share one slot.

---

## 3. Session 0 character creation (p101–113)

1. **Background skills.** Each pick is one category, then 2 of its 3 skills:
   - Childhood (Table 12): Rank 1.
   - Adolescence (Table 13): Rank 1.
   - Career (Table 14): Rank 3.
   - Hobby (Table 15): Rank 2.
   - No double-dipping: the same skill can't come from two backgrounds.
   - Only write skills with Rank 1+.
2. **Combat skills.**
   - Humans always get **Unarmed Combat at Rank 3** (animals get Slice Attack at Rank 3).
   - The second combat skill comes from one of:
     - **a weapon** you brought, as its weapon skill at Rank 3;
     - **a low-cost Attack Spell** at Rank 3 (needs Intelligence 4+), plus 5 Standard Mana Potions;
     - **no weapon:** a Hand-to-Hand skill (Pugilism, Foot Soldier, Noggin Nocker, Wrasslin') at Rank 3 with its Damage Effect, plus a Bronze Weapon Box.
3. **Stats:** use the standard array or roll (section 1), then record the mods.
4. **Evade:** record the DEX mod as the Evade bonus.
5. **Health Bar:** write the CON mod in all 10 slots.
6. **Mana and Spells:**
   - Max Mana = Enhanced Intelligence score.
   - Add Heal to the Hotlist.
7. **Move 20 / Step 10.**
8. **AI Favor and size:** AI Favor 1 (Human); size Medium (4).
9. **Past Trauma, Loose End, and Regret:** one of each (Tables 22–24).
10. **Starting gear** (p113+).

Each skill's **Check Type** is one of:
- **Evade:** all Attack skills, rolled against the target's Evade.
- **Passive:** never rolled.
- **Unopposed** or **Opposed:** see each skill's entry.

Third Floor (Level 10) crawlers, Races, and Classes are covered on p115+ (not summarized here).

---

## 4. Checks and Difficulty

**Core check (p58):** d20 + Stat mod + Skill Rank (+ Buffs / − Debuffs), compared against the Difficulty. Meeting it counts as success.

**Untrained (p58):**
- Attack or Utility skills: you can try, but roll with Disadvantage and add only the Stat mod.
- Spells: need Ranks, unless cast from a scroll.
- Passive skills: can't be attempted untrained.

**Difficulty formulas (p59), where F = current Floor number:**
| Check | Difficulty |
|---|---|
| Opposed (someone resists you) | 10 + their relevant Stat mod + F |
| Unopposed (the dungeon itself) | 10 + 2F |
| Stat Check (no skill added) | 10 + F |

**Party Skill Check (p59–60):** everyone rolls. If half or more succeed, the party succeeds. No helping.
- An Amazing Success or better flips one failed party member to a success.
- A Major Fail or worse flips one success to a failure.

**Advantage / Disadvantage (p60):**
- Roll 2d20 and keep the higher (Advantage) or the lower (Disadvantage).
- Advantage and Disadvantage cancel each other one-for-one, and multiple sources of the same don't stack.
- **Mobs:** Advantage = +5 to that Mob's Difficulty; Disadvantage = −5.
- **A Disadvantaged mob attack** gives the target a free Evade Check. If that fails, the target can still spend an Action to Evade normally.

**Degrees of success (p60–61, combat effects p79–80):**
| Result | Meaning | In combat |
|---|---|---|
| Natural 20 (Critical Hit) | Best possible result; always hits | Roll **double the base damage dice**, then add the Stat mod and Buffs. On Evade: Advantage on your next attack vs. that Mob |
| Beat by 10+ (Amazing Success) | Extra impact | Attack: **+F bonus damage**. Evade: Advantage on your next attack vs. that Mob |
| Beat by 0–9 (Success) | It works | Attack hits; roll damage |
| Miss by 1–2 (Near Miss) | GM announces it | Allies can **Intervene** (+1d6) to turn it into a success |
| Miss by 3–9 (Fail) | It doesn't work (GM may fail forward) | Miss / fail to Evade |
| Miss by 10+ (Major Fail) | Fail with a consequence | Evade: take **+F extra damage** and a **Minor Injury** after combat |
| Natural 1 (Critical Fail) | Worst possible outcome; always misses | Evade: take **double damage** and a **Major Injury** after combat |

Critical results replace (don't stack with) the "by 10 or more" results. A crawler who Major or Critical Fails can't retry that skill in the same scene (p61).

**AI Favor (p61, p112):** spend 1 to either:
- reroll a d20 once per Check, before the result is announced (never a Natural 1); or
- gain one extra **non-Attack** Action in combat, once per round.

---

## 5. Combat

### Time and actions (p63–64)
- **Round:** about 10 seconds, containing every Mob's and crawler's Actions.
- **Each crawler gets 2 Actions per round.**
  - Actions can be split up and taken in any order, interleaved with teammates.
  - You can wait for a teammate, but you can't hold Actions into the next round.
- **Every Action includes a free 10 ft Step.**
- Use tokens or coins so everyone (especially the GM) can see who has Actions left.
- **Low-quality Mobs:** 1 Move Action + 1 other Action (usually an Attack) per round. They can move twice instead (p270).
- **Elites and Bosses:** **1 Action per crawler** in the fight, even if crawlers are down or dead (p81, p270).

### Starting combat (p80)
1. **Establish location:** where everyone is, terrain, and obvious threats.
2. **Surprise:** normally **Mobs act first**.
   - If the crawlers surprise unaware Mobs, they get **one free Action** before the first round. This happens only once.
   - Surprise is an INT-Opposed Ambush or Stealth check: 10 + Mob INT + F (p271).
   - Crawlers can't surprise Mobs that are already aware of them.

### The combat round (p80–86) — there is no initiative
1. **Mob Action Declaration:** the GM announces what every Mob will do: movement, which attacks, and whom they target.
2. **Crawler Reaction Phase:** crawlers can spend Actions on **Interrupts**. These count against their 2 Actions.
   - **Evade:** roll a separate Evade Check against every attack aimed at you this round. Difficulty = that Mob's attack value (10 + its attack Stat mod + F). A successful Evade against an Area Attack halves the damage.
   - **Intervene:** add 1d6 to an ally's d20 roll after it's announced (not Stat Checks). Best used on a Near Miss.
   - **Catcher** (needs Ranks in the Catcher skill): take the hit for an adjacent ally, stepping into place if needed. You can't Evade the hit you catch.
   - **Taunt:** INT-Opposed Taunt check that redirects a Mob's attack to you. You can then spend an Action to Evade.
   - **Healing:** cast a healing Spell or use a healing item. It applies *before* the Mob's damage.
3. **Mob Action Resolution:** the GM rolls damage for every attack that wasn't evaded (dice + Stat mod) and applies effects and Debuffs. Crawlers apply DR, then mark off Health Bar slots.
4. **Crawler Action Phase:** crawlers spend their remaining Actions in any order. The options:
   - **Attack:**
     - Roll d20 + Rank + Stat mod against the Mob's **Evade = 10 + DEX mod + F**.
     - Swapping in a Hotlist weapon is free as part of the attack.
     - Melee range is 5 ft (Reach weapons 10 ft). Ranged attacks beyond their range auto-fail.
     - Ranged and spell attacks made within an enemy's melee reach have Disadvantage.
   - **Cast a Spell:** pay its Mana. The Spell must be on the Hotlist.
   - **Make a Check:** use a skill.
   - **Look for Clues:** Boss fights only. An Unopposed Perception or Investigation check that reveals a clue.
   - **Healing:** First Aid, items, or Spells.
   - **Call a Play:** propose an Action and roll 2d6, keeping the higher. The ally who does it adds that to the check, or to damage if they already succeeded.
   - **Intervene:** as in Step 2.
   - **Move:** 20 ft plus a Step.
   - **Retrieve:** inventory → Hotlist or hand. The item can't be used in the same Action.
   - **Use a Hotlist item.**
5. **Clean Up:**
   - End-of-round effects apply: Buffs, Debuff damage, Regeneration.
   - Each **Dying** crawler's countdown drops by 1.
   - Everyone's Actions reset.
   - If one side is defeated, combat ends; otherwise go back to Step 1.

### Attack modifiers (p84–85)
- **Cover** (beyond melee range only), **darkness, severe weather, shifting ground:** attacker has Disadvantage.
- **High ground:** Advantage.
- **Size:**
  - Advantage against targets 4+ size classes bigger; Disadvantage against targets 4+ smaller.
  - A big attacker with a Disadvantaged melee attack adds its size value to damage.
  - Sizes: 1 Tiny, 2 Small, 3 Petite, 4 Medium, 5 Large, 6 Huge, 7 Colossal, 8 Gargantuan.
- **Unseen attackers:** Advantage. Attacking a target you can't see: Disadvantage.

### Area attacks (p83–84)
- One attack roll against a chosen target; on a hit, damage is rolled once and applied to everyone in the area, friend or foe.
- **Splash** zones take half damage.
- Evading halves the damage (a quarter in a splash zone). A Step can't get you out of the blast.
- Area types:
  - **Blast:** from the target point.
  - **Burst:** from the caster.
  - **Line:** 5 ft wide.
  - **Cone:** a 60° arc.

### Damage (p85, p93–94)
- **Damage roll:** base damage die from the skill (higher Ranks add dice) + Stat mod.
- **Unarmed attacks** add one Damage Effect (e.g., Iron Punch, Smush).
- **Order of reduction:**
  1. Damage Resistance (DR)
  2. Elemental Resistance (halves that type)
  3. Vulnerability (doubles that type)
  4. Immunity (zero, and ignores that damage's Debuffs)
- **Multiple damage types:** split the damage evenly and apply each type's rules to its share.

### Applying damage to the Health Bar (p94)
- If the remaining damage is **less than one slot's value, nothing happens.**
- Otherwise remove slots one at a time while the remaining damage still covers a slot's value. The leftover is ignored. In practice, **slots lost = damage ÷ slot value, rounded down.**
  - *Example:* 22 damage against 4-point slots removes 5 slots (20); the leftover 2 is lost.
- **Healing is always in whole slots** (e.g., Heal = 2 slots, i.e., 20%), never above 100%.

### 0% Health and Dying (p94, p97)
- **Crawlers at 0%** gain the **Dying** Debuff:
  - no Actions, no movement, no speech, no HUD;
  - they die after a number of rounds equal to their **CON mod**;
  - the countdown drops by 1 at each Clean Up **and** each time they would take damage;
  - healing at least 1 slot ends it. If they're healed during the Crawler Action Phase, they can still use any Actions they had left.
- **Mobs die instantly at 0%.** GM-controlled crawlers die slowly, like player crawlers.

### Debuffs (p95–97)
- No limit on how many a creature can have, but the same Debuff doesn't stack unless it says **Stackable**.
- **Debuff damage** happens at the end of each round and **bypasses DR** (other Resistances still apply).
- **Last-chance CON check:** if Debuff damage would drop a crawler to 0%, they first make a CON Stat Check (10 + F). On a success the Debuff ends and the damage is avoided.
- **On Mobs:** Debuff damage applies at end of round. Disadvantage = −5 to the Mob's relevant Difficulty, plus a free Evade against its attack. A "−X" penalty lowers the Mob's Difficulty by X.
- **Common Debuffs (Table 11, p97):**
  - **Burned:** 1d10+F fire per round. DEX check as an Action to put it out.
  - **Poisoned:** 1d8+F per round, Stackable, until an antidote.
  - **Blood Trail:** 1d6+F per round, Stackable, until bandaged or First Aid.
  - **Staggered:** next Action can't be a Move; an Attack has Disadvantage.
  - **Stunned:** Disadvantage on your next Check.
  - **Shocked:** lose your next Action.
  - **Paralyzed:** no Actions until the end of next round.
  - **Held:** no Move or Step; attacks against you have Advantage.
  - **Take Down:** prone; attacks against you have Advantage.
  - **Terrified:** no Move or Step, attacks have Disadvantage.
  - **Woozy:** no DEX mod on Attack or Evade.
  - **Blinded:** Disadvantage on sight-based checks.
  - **Muted:** no speaking or Spells.
  - **The Taint:** can't be healed.
  - **Fatigued:** −1 to all checks and half Move; Stackable until a long rest.
- **Injuries (p96):**
  - **Minor Injury:** −2 to all checks until a short rest.
  - **Major Injury:** −5 until a long rest.
  - Taking the same injury twice makes it Long-Term (Minor: long rest; Major: full 30-hour day).

### Resting and recovery (p94–95)
| Rest | Health | Mana |
|---|---|---|
| Each full hour out of combat | +1 slot | +5 |
| Short rest (2 h) | +5 slots | Half of max Mana |
| Long rest (8 h) | Full (also clears Fatigued) | Full |
| Full day (30 h) | Full (needed for long-term injuries) | Full |

### Crawler vs. crawler (p87)
- PvP is off by default and needs table agreement.
- **This is the only time initiative is used:** each round both roll **d20 + DEX**; high goes first, ties are simultaneous. A sneak attack rolls first-round initiative with Advantage.
- Each player gets 1 Action, because their other Action is Evade.
- The attacker's attack total becomes the Difficulty of the defender's Evade.

---

## 6. Mobs and Bosses (p270–272)

| Entry | Mob | Boss |
|---|---|---|
| **Stats** | Base 1 in each stat, plus 3 points per Level | Base 5 in each stat, plus Table 50 points per Level |
| **Health Bar slots** | = Level (max 10); each slot = the Mob's CON mod | Table 50: Neighborhood 10+F, Borough 15+F, City 20+F, Province 25+F, Country 30+F, Floor 40+F |
| **Evade** (Difficulty to hit it) | 10 + DEX mod + F | Same |
| **Attack value** (Difficulty to Evade it) | 10 + attack Stat mod + F | Same |
| **Surprise** | 10 + INT mod + F | Same |
| **DR** | = Floor number (+1–2 if armored, −1–2 for casters). A Mob from another floor uses its home floor | Same |
| **Move** | 20 ft + Step typical for humanoids | — |
| **Actions per round** | 1 Move + 1 other | 1 per crawler in the fight |

**Mob level, floor, and damage dice (Table 51):**
| Mob levels | Damage dice | Typical floors |
|---|---|---|
| 1–4 | 1d | Tutorial floors |
| 5–9 | 2d | Tutorial floors |
| 10–29 | 3d | 3–4 |
| 30–59 | 5d | 5–7 |
| 60–99 | 7d | 8–10 |
| 100–159 | 9d | 11–13 |
| 160–249 | 12d | 14–16 |
| 250+ | 15d | 17–18 |

- d6 is the standard damage die.
- **Bosses** use the next row down from the floor's Mobs:
  - Neighborhood Bosses: low end of that range.
  - Borough Bosses: middle.
  - City Bosses: high end.
- Low-level Mobs appear in large numbers. Mobs at or above the party's level usually come in a group the size of the party.

**Mob vs. Mob (p83):** GMs don't roll d20s. Either pick the winner, compare stats, or roll 1d12 on Table 8:
| 1d12 | Result |
|---|---|
| 1 | Attacker Major Fails |
| 2–4 | Misses |
| 5–8 | Hits if its stat is higher |
| 9–11 | Hits |
| 12 | Amazing Success: +2F damage |

---

## 7. Instructions for the AI assistant

- **Follow the formulas above exactly.**
  - Health is a 10-slot Health Bar worth the CON mod per slot, never "HP = …".
  - Mana is the Enhanced INT score.
  - Evade is d20 + DEX mod rolled by the player.
  - The GM never rolls d20s.
- **In combat rulings, use the five-step round** (declare → react → resolve → crawler actions → clean up). Never ask anyone to roll initiative unless it's crawler-vs-crawler PvP.
- **When building a Session 0 character:**
  - Use the background, skill-rank, and stat rules in section 3.
  - Only list skills at Rank 1+.
  - Leave `[TBD]` for choices the player hasn't made.
- **If something isn't covered here,** say so and point to the relevant page of the Core Rulebook instead of inventing a rule.
