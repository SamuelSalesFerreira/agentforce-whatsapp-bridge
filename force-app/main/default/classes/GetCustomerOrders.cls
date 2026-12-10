/**
 * Invocable action used by the WhatsApp store agent.
 * The phone number comes from the bridge (WhatsApp wa_id), never from the
 * customer's free text, so a customer can only see their own orders.
 */
public with sharing class GetCustomerOrders {
    @InvocableMethod(
        label='Get Customer Orders'
        description='Returns the orders of the customer identified by their WhatsApp number.'
    )
    public static List<Response> getOrders(List<Request> requests) {
        List<Response> responses = new List<Response>();
        for (Request req : requests) {
            responses.add(lookup(req));
        }
        return responses;
    }

    private static Response lookup(Request req) {
        Response res = new Response();
        res.customerFound = false;
        res.orderCount = 0;
        res.ordersSummary = '';

        String digits = normalize(req.customerPhone);
        if (String.isBlank(digits)) {
            return res;
        }

        List<Contact> contacts = [
            SELECT Id, FirstName
            FROM Contact
            WHERE WhatsApp_Number__c = :digits
            WITH USER_MODE
            LIMIT 1
        ];
        if (contacts.isEmpty()) {
            return res;
        }

        res.customerFound = true;
        res.customerFirstName = contacts[0].FirstName;

        String orderFilter = String.isBlank(req.orderNumber)
            ? null
            : req.orderNumber.trim().toUpperCase();

        List<Store_Order__c> orders = [
            SELECT Name, Status__c, Total__c, Items__c, Tracking_Code__c,
                   Estimated_Delivery__c, CreatedDate
            FROM Store_Order__c
            WHERE Contact__c = :contacts[0].Id
            WITH USER_MODE
            ORDER BY CreatedDate DESC
            LIMIT 10
        ];

        List<String> lines = new List<String>();
        for (Store_Order__c o : orders) {
            if (orderFilter != null && o.Name != orderFilter) {
                continue;
            }
            lines.add(describe(o));
        }
        res.orderCount = lines.size();
        res.ordersSummary = String.join(lines, '\n');
        return res;
    }

    @TestVisible
    private static String normalize(String phone) {
        if (phone == null) {
            return null;
        }
        return phone.replaceAll('[^0-9]', '');
    }

    private static String describe(Store_Order__c o) {
        List<String> parts = new List<String>{
            o.Name,
            'status: ' + o.Status__c
        };
        if (o.Total__c != null) {
            parts.add('total: R$ ' + o.Total__c.setScale(2));
        }
        if (String.isNotBlank(o.Items__c)) {
            parts.add('items: ' + o.Items__c.replace('\n', ', '));
        }
        if (String.isNotBlank(o.Tracking_Code__c)) {
            parts.add('tracking: ' + o.Tracking_Code__c);
        }
        if (o.Estimated_Delivery__c != null) {
            parts.add('estimated delivery: ' + String.valueOf(o.Estimated_Delivery__c));
        }
        return String.join(parts, ' | ');
    }

    public class Request {
        @InvocableVariable(
            required=true
            description='WhatsApp number of the customer, provided by the bridge.'
        )
        public String customerPhone;

        @InvocableVariable(
            description='Optional order number (e.g. PED-0001) to filter a single order.'
        )
        public String orderNumber;
    }

    public class Response {
        @InvocableVariable(description='True when a Contact matches the WhatsApp number.')
        public Boolean customerFound;

        @InvocableVariable(description='First name of the customer.')
        public String customerFirstName;

        @InvocableVariable(description='Number of orders returned.')
        public Integer orderCount;

        @InvocableVariable(description='One line per order: number, status, total, items, tracking and estimated delivery.')
        public String ordersSummary;
    }
}