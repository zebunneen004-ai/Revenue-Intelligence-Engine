// ADMIN ONLY: seed fictional Lead records in a personal Developer Edition.
// No conversion, Account, Contact, Opportunity, or credential changes.
Organization org = [SELECT OrganizationType FROM Organization LIMIT 1];
System.assertEquals('Developer Edition', org.OrganizationType, 'Developer Edition only');
System.assertEquals(0, [SELECT COUNT() FROM Lead WHERE Company LIKE 'SYN - LEAD - %'],
    'Seed namespace is not empty. Do not rerun or append blindly.');
List<String> countries = new List<String>{'Bahrain','Kuwait','Oman','Qatar','Saudi Arabia','United Arab Emirates'};
List<String> statuses = new List<String>{'Open - Not Contacted','Working - Contacted','Closed - Not Converted'};
Set<String> allowedStatuses = new Set<String>();
for (LeadStatus s : [SELECT MasterLabel FROM LeadStatus WHERE IsConverted = false]) {
    allowedStatuses.add(s.MasterLabel);
}
for (String s : statuses) {
    System.assert(allowedStatuses.contains(s), 'Required status missing: ' + s);
}
List<String> sources = new List<String>();
for (Schema.PicklistEntry e : Lead.LeadSource.getDescribe().getPicklistValues()) {
    if (e.isActive()) sources.add(e.getValue());
}
sources.sort();
System.assert(sources.size() >= 3, 'At least three active lead sources required');
List<Lead> leads = new List<Lead>();
for (Integer m = 0; m < countries.size(); m++) {
    for (Integer i = 1; i <= 20; i++) {
        String key = String.valueOf(m+1) + '-' + (i < 10 ? '0' : '') + String.valueOf(i);
        leads.add(new Lead(
            LastName = 'Fictional Lead ' + key,
            Company = 'SYN - LEAD - ' + key,
            Country = countries[m],
            Status = statuses[Math.mod(i-1, statuses.size())],
            LeadSource = sources[Math.mod(i+m-1, 3)]
        ));
    }
}
System.assertEquals(120, leads.size());
insert leads;
Set<Id> ids = new Map<Id,Lead>(leads).keySet();
List<Lead> saved = [SELECT Id, Company, Country, IsConverted, Status, LeadSource
                    FROM Lead WHERE Id IN :ids];
System.assertEquals(120, saved.size());
Map<String,Integer> counts = new Map<String,Integer>();
for (Lead l : saved) {
    System.assert(l.Company.startsWith('SYN - LEAD - '), 'Unexpected company');
    System.assertEquals(false,l.IsConverted,'Unexpected conversion');
    System.assert(countries.contains(l.Country),'Unexpected lead country');
    System.assert(statuses.contains(l.Status),'Unexpected lead status');
    System.assert(sources.contains(l.LeadSource),'Unexpected source');
    counts.put(l.Country, (counts.containsKey(l.Country) ? counts.get(l.Country) : 0) + 1);
}
for (String country : countries) System.assertEquals(20,counts.get(country));
System.assertEquals(120,[SELECT COUNT() FROM Lead WHERE Company LIKE 'SYN - LEAD - %']);
System.debug(LoggingLevel.WARN,'RI_LEAD_SEED_PASS: 120 leads; 20 per country; 0 converted. Sources: '+JSON.serialize(new List<String>{sources[0],sources[1],sources[2]}));
