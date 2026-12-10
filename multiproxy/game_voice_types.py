"""The voice types that ship with Skyrim and its official add-ons, lower case: the one place this list is kept.

Read from the VTYP records of the game's own masters (Skyrim.esm 143, Update.esm 0, Dawnguard.esm 21, HearthFires.esm 0, Dragonborn.esm 19; 2026-12-07), and the same 183
SkyrimNet's `voice-types` route names for those five files. Automatic voices gives a voice only to an NPC with one of these: anything else is a mod's own voice.
The list is whole, so it also holds the one-person voices of the game's named characters and the creature voices.
"""
STANDARD = frozenset("""
    crashspawnvoice cratronachflamevoice cratronachfrostvoice cratronachstormvoice crbearvoice crchaurusinsectvoice crchaurusvoice crchickenvoice crcowvoice crdeervoice crdogdeathhound
    crdoghusky crdogvoice crdragonpriestvoice crdragonvoice crdraugrvoice crdremoravoice crdwarvencenturionvoice crdwarvenspherevoice crdwarvenspidervoice crfalmervoice crfishmanvoice
    crfoxvoice crfrostbitespidergiantvoice crfrostbitespidervoice crgargoylevoice crgiantvoice crgoatvoice crhagravenvoice crharevoice crhorkervoice crhorsevoice cricewraithvoice
    crmammothvoice crmistmanvoice crmudcrabvoice crnetchvoice crsabrecatvoice crscribvoice crseekervoice crskeevervoice crskeletonvoice crslaughterfishvoice crsprigganvoice crtrollvoice
    cruniquealduin cruniqueodahviing cruniquepaarthurnax crwerewolfvoice crwispvoice crwitchlightvoice crwolfvoice dlc1femaleuniquefura dlc1femaleuniquevalerica dlc1femalevampire
    dlc1ld_femalenorduniquekatria dlc1maleuniquedexion dlc1maleuniqueflorentius dlc1maleuniquegaran dlc1maleuniquegelebor dlc1maleuniquegunmar dlc1maleuniqueharkon dlc1maleuniqueisran
    dlc1maleuniquejiub dlc1maleuniquesnowelfghost dlc1maleuniquevyrthur dlc1malevampire dlc1seranavoice dlc2crbristlebackvoice dlc2crgiantvoicekarstaag dlc2femaledarkelfcommoner
    dlc2femaleuniquefrea dlc2maledarkelfcommoner dlc2maledarkelfcynical dlc2maleuniqueadril dlc2maleuniquelleril dlc2maleuniquemiraak dlc2maleuniquemodyn dlc2maleuniqueneloth
    dlc2maleuniquestorn dlc2rieklingvoice dlc2uniquebardinstruments femaleargonian femalechild femalecommander femalecommoner femalecondescending femalecoward femaledarkelf femaleelfhaughty
    femaleeventoned femalekhajiit femalenord femaleoldgrumpy femaleoldkindly femaleorc femaleshrill femalesoldier femalesultry femaleuniqueastrid femaleuniqueazura femaleuniqueboethiah
    femaleuniquedelphine femaleuniqueelenwen femaleuniqueghost femaleuniquekarliah femaleuniquemaven femaleuniquemephala femaleuniquemeridia femaleuniquemirabelleervine femaleuniquenamira
    femaleuniquenightmother femaleuniquenocturnal femaleuniquevaermina femaleuniquevex femaleyoungeager maleargonian malebandit malebrute malechild malecommander malecommoner
    malecommoneraccented malecondescending malecoward maledarkelf maledrunk maleelfhaughty maleeventoned maleeventonedaccented maleforsworn maleguard malekhajiit malenord malenordcommander
    maleoldgrumpy maleoldkindly maleorc maleslycynical malesoldier maleuniqueamaundmotierre maleuniqueancano maleuniquearngeir maleuniqueaventusaretino maleuniquebrynjolf maleuniquecicero
    maleuniqueclavicusvile maleuniquedbblackdoor maleuniquedbguardian maleuniquedbspectrallachance maleuniquedelvinmallory maleuniqueemperor maleuniqueesbern maleuniquegallus
    maleuniquegalmar maleuniqueghost maleuniqueghostsvaknir maleuniquehadvar maleuniquehermaeusmora maleuniquehircine maleuniquekodlakwhitemane maleuniquemalacath maleuniquemehrunesdagon
    maleuniquemercerfrey maleuniquemgaugur maleuniquemolagbal maleuniquenazir maleuniqueperyite maleuniqueseptimus maleuniquesheogorath maleuniquesongofthedragonborn1
    maleuniquesongofthedragonborn2 maleuniquetullius maleuniqueulfric malewarlock maleyoungeager specialfemaleuniquegormlaith specialmaleuniqueborri specialmaleuniqueeinarth
    specialmaleuniquefelldir specialmaleuniquehakon specialmaleuniquetsun specialmaleuniquewulfgar
""".split())


def is_standard(voice_type) -> bool:
    """False for a mod's voice and for none at all (doubt means keep)."""
    return bool(voice_type) and str(voice_type).strip().lower() in STANDARD
