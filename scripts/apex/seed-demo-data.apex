// Seeds the demo store: 3 customers with WhatsApp numbers and a few orders.
// Safe to re-run: it reuses customers by WhatsApp number and only adds orders
// to customers that have none.
// To test with your own phone, add it below (digits only, with country code).
Map<String, List<String>> customers = new Map<String, List<String>>{
    '5511900000001' => new List<String>{ 'Ana', 'Souza' },
    '5511900000002' => new List<String>{ 'Bruno', 'Lima' },
    '5511900000003' => new List<String>{ 'Carla', 'Mendes' }
};

Map<String, Contact> byPhone = new Map<String, Contact>();
for (Contact c : [SELECT Id, WhatsApp_Number__c FROM Contact WHERE WhatsApp_Number__c IN :customers.keySet()]) {
    byPhone.put(c.WhatsApp_Number__c, c);
}
List<Contact> toInsert = new List<Contact>();
for (String phone : customers.keySet()) {
    if (!byPhone.containsKey(phone)) {
        List<String> n = customers.get(phone);
        Contact c = new Contact(FirstName = n[0], LastName = n[1], WhatsApp_Number__c = phone);
        toInsert.add(c);
        byPhone.put(phone, c);
    }
}
insert toInsert;

Set<Id> withOrders = new Set<Id>();
for (Store_Order__c o : [SELECT Contact__c FROM Store_Order__c WHERE Contact__c != null]) {
    withOrders.add(o.Contact__c);
}

Date today = Date.today();
List<Store_Order__c> orders = new List<Store_Order__c>();
for (String phone : byPhone.keySet()) {
    Id cid = byPhone.get(phone).Id;
    if (withOrders.contains(cid)) continue;
    orders.add(new Store_Order__c(Contact__c = cid, Status__c = 'Shipped', Total__c = 249.90,
        Items__c = '1x Tênis de corrida\n2x Meia esportiva', Tracking_Code__c = 'BR' + phone.right(6) + 'SP',
        Estimated_Delivery__c = today.addDays(3)));
    orders.add(new Store_Order__c(Contact__c = cid, Status__c = 'Picking', Total__c = 89.90,
        Items__c = '1x Garrafa térmica', Estimated_Delivery__c = today.addDays(7)));
    orders.add(new Store_Order__c(Contact__c = cid, Status__c = 'Delivered', Total__c = 159.00,
        Items__c = '1x Mochila'));
}
insert orders;
System.debug('Customers: ' + byPhone.size() + ', new orders: ' + orders.size());
