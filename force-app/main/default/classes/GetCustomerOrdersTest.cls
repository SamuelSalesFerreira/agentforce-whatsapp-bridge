@IsTest
private class GetCustomerOrdersTest {
    @TestSetup
    static void setup() {
        Contact c = new Contact(
            FirstName = 'Ana',
            LastName = 'Souza',
            WhatsApp_Number__c = '5511987654321'
        );
        insert c;
        insert new List<Store_Order__c>{
            new Store_Order__c(Contact__c = c.Id, Status__c = 'Shipped', Total__c = 199.90, Tracking_Code__c = 'BR123'),
            new Store_Order__c(Contact__c = c.Id, Status__c = 'Received', Total__c = 50)
        };
        insert new Contact(FirstName = 'Bruno', LastName = 'Lima', WhatsApp_Number__c = '5511900000000');
    }

    static GetCustomerOrders.Response run(String phone, String orderNumber) {
        GetCustomerOrders.Request req = new GetCustomerOrders.Request();
        req.customerPhone = phone;
        req.orderNumber = orderNumber;
        return GetCustomerOrders.getOrders(new List<GetCustomerOrders.Request>{ req })[0];
    }

    @IsTest
    static void returnsOrdersForFormattedPhone() {
        GetCustomerOrders.Response res = run('+55 (11) 98765-4321', null);
        Assert.isTrue(res.customerFound);
        Assert.areEqual('Ana', res.customerFirstName);
        Assert.areEqual(2, res.orderCount);
        Assert.isTrue(res.ordersSummary.contains('BR123'));
    }

    @IsTest
    static void filtersByOrderNumber() {
        String name = [SELECT Name FROM Store_Order__c WHERE Status__c = 'Shipped' LIMIT 1].Name;
        GetCustomerOrders.Response res = run('5511987654321', name.toLowerCase());
        Assert.areEqual(1, res.orderCount);
        Assert.isTrue(res.ordersSummary.startsWith(name));
    }

    @IsTest
    static void doesNotLeakOtherCustomersOrders() {
        GetCustomerOrders.Response res = run('5511900000000', null);
        Assert.isTrue(res.customerFound);
        Assert.areEqual(0, res.orderCount);
    }

    @IsTest
    static void unknownOrBlankPhone() {
        Assert.isFalse(run('5599999999999', null).customerFound);
        Assert.isFalse(run('', null).customerFound);
        Assert.isNull(GetCustomerOrders.normalize(null));
    }
}
