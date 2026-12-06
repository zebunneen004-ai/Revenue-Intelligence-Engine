// ADMIN ONLY. Actual conversions in personal Developer Edition, isolated from SYN - pipeline.
// Run once after the 120-lead seed and read-only visibility check.
Organization org = [SELECT OrganizationType FROM Organization LIMIT 1];
System.assertEquals('Developer Edition', org.OrganizationType, 'Developer Edition only');
String leadPattern = 'SYN - LEAD - %';
String isolatedPattern = 'RI Lead Conversion - %';
System.assertEquals(0, [SELECT COUNT() FROM Account WHERE Name LIKE :isolatedPattern],
    'Conversion account namespace is not empty');
System.assertEquals(0, [SELECT COUNT() FROM Opportunity WHERE Name LIKE :isolatedPattern],
    'Conversion opportunity namespace is not empty');
List<LeadStatus> convertedStatuses = [SELECT MasterLabel FROM LeadStatus WHERE IsConverted = true AND MasterLabel = 'Closed - Converted'];
System.assertEquals(1, convertedStatuses.size(), 'Expected converted status unavailable');
String convertedStatus = convertedStatuses[0].MasterLabel;
List<String> countries = new List<String>{'Bahrain','Kuwait','Oman','Qatar','Saudi Arabia','United Arab Emirates'};
List<Integer> targets = new List<Integer>{5,7,4,8,12,9};
List<Integer> linkedTargets = new List<Integer>{3,5,2,6,8,6};
List<Lead> existing = [SELECT Id, Company, Country, IsConverted, ConvertedOpportunityId
                       FROM Lead WHERE Company LIKE :leadPattern ORDER BY Company];
System.assertEquals(120, existing.size(), 'Expected exact seed size');
Map<String,Lead> byCompany = new Map<String,Lead>();
for (Lead l : existing) {
    System.assertEquals(false,l.IsConverted,'Already converted; do not rerun');
    System.assertEquals(null,l.ConvertedOpportunityId,'Unexpected existing link');
    System.assert(!byCompany.containsKey(l.Company),'Duplicate seed company');
    byCompany.put(l.Company,l);
}
// Preserve existing pipeline namespace membership and open amounts.
Map<Id,Account> priorAccounts = new Map<Id,Account>([SELECT Id, Name, BillingCountry FROM Account WHERE Name LIKE 'SYN - %']);
Map<Id,Opportunity> priorOpps = new Map<Id,Opportunity>([SELECT Id, AccountId, Name, Amount, StageName, CloseDate, IsClosed, IsWon, OwnerId, Type, ForecastCategoryName, Probability, NextStep FROM Opportunity WHERE Name LIKE 'SYN - %']);
List<Lead> selected = new List<Lead>();
List<Boolean> linkFlags = new List<Boolean>();
List<Account> accounts = new List<Account>();
for (Integer m=0; m<countries.size(); m++) {
    for (Integer i=1; i<=20; i++) {
        String key = String.valueOf(m+1)+'-'+(i<10?'0':'')+String.valueOf(i);
        Lead l = byCompany.get('SYN - LEAD - '+key);
        System.assert(l != null, 'Missing seed lead: '+key);
        System.assertEquals(countries[m],l.Country,'Unexpected country');
        if (i<=targets[m]) {
            selected.add(l);
            linkFlags.add(i<=linkedTargets[m]);
            accounts.add(new Account(Name='RI Lead Conversion - Account '+key, BillingCountry=l.Country));
        }
    }
}
System.assertEquals(45,selected.size());
insert accounts;
List<Database.LeadConvert> requests = new List<Database.LeadConvert>();
Map<Id,Boolean> expectedLinks = new Map<Id,Boolean>();
Map<Id,Id> expectedAccounts = new Map<Id,Id>();
for (Integer i=0; i<selected.size(); i++) {
    Database.LeadConvert req = new Database.LeadConvert();
    req.setLeadId(selected[i].Id);
    req.setAccountId(accounts[i].Id);
    req.setConvertedStatus(convertedStatus);
    req.setDoNotCreateOpportunity(!linkFlags[i]);
    if (linkFlags[i]) req.setOpportunityName('RI Lead Conversion - Opportunity '+selected[i].Company.substring('SYN - LEAD - '.length()));
    requests.add(req);
    expectedLinks.put(selected[i].Id,linkFlags[i]);
    expectedAccounts.put(selected[i].Id,accounts[i].Id);
}
List<Database.LeadConvertResult> results = Database.convertLead(requests,true);
System.assertEquals(45,results.size());
Set<Id> oppIds = new Set<Id>();
Set<Id> contactIds = new Set<Id>();
for (Integer i=0; i<results.size(); i++) {
    Database.LeadConvertResult r = results[i];
    System.assert(r.isSuccess(),'Conversion failed');
    System.assertEquals(accounts[i].Id,r.getAccountId(),'Wrong conversion account');
    System.assert(r.getContactId()!=null,'Missing contact');
    contactIds.add(r.getContactId());
    System.assertEquals(linkFlags[i],r.getOpportunityId()!=null,'Unexpected opportunity outcome');
    if (r.getOpportunityId()!=null) oppIds.add(r.getOpportunityId());
}
System.assertEquals(45,contactIds.size());
System.assertEquals(30,oppIds.size());
List<Lead> afterLeads = [SELECT Id, Company, Country, IsConverted, ConvertedAccountId, ConvertedOpportunityId FROM Lead WHERE Company LIKE :leadPattern];
System.assertEquals(120,afterLeads.size());
Integer converted = 0;
Integer linked = 0;
for (Lead l : afterLeads) {
    Boolean expected = expectedLinks.containsKey(l.Id);
    System.assertEquals(expected,l.IsConverted,'Conversion status mismatch');
    System.assertEquals(expected && expectedLinks.get(l.Id)==true,l.ConvertedOpportunityId!=null,'Opportunity link mismatch');
    if (expected) {
        converted++;
        System.assertEquals(expectedAccounts.get(l.Id),l.ConvertedAccountId,'Wrong account');
    }
    if (l.ConvertedOpportunityId!=null) {
        linked++;
        System.assert(oppIds.contains(l.ConvertedOpportunityId),'Unexpected linked opportunity');
    }
}
System.assertEquals(45,converted);
System.assertEquals(30,linked);
System.assertEquals(45,[SELECT COUNT() FROM Account WHERE Name LIKE :isolatedPattern]);
System.assertEquals(30,[SELECT COUNT() FROM Opportunity WHERE Name LIKE :isolatedPattern]);
Map<Id,Account> afterAccounts = new Map<Id,Account>([SELECT Id, Name, BillingCountry FROM Account WHERE Name LIKE 'SYN - %']);
Map<Id,Opportunity> afterOpps = new Map<Id,Opportunity>([SELECT Id, AccountId, Name, Amount, StageName, CloseDate, IsClosed, IsWon, OwnerId, Type, ForecastCategoryName, Probability, NextStep FROM Opportunity WHERE Name LIKE 'SYN - %']);
System.assertEquals(priorAccounts.keySet(),afterAccounts.keySet(),'Existing account membership changed');
System.assertEquals(priorOpps.keySet(),afterOpps.keySet(),'Existing opportunity membership changed');
for (Id id : priorAccounts.keySet()) System.assertEquals(priorAccounts.get(id),afterAccounts.get(id),'Existing account fields changed');
for (Id id : priorOpps.keySet()) System.assertEquals(priorOpps.get(id),afterOpps.get(id),'Existing opportunity fields changed');
System.debug(LoggingLevel.WARN,'RI_LEAD_CONVERSION_PASS: 120 leads; 45 converted; 30 opportunity-linked; 15 without opportunity; existing pipeline scope unchanged.');
