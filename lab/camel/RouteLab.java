import org.apache.camel.builder.RouteBuilder;
import org.apache.camel.component.mock.MockEndpoint;
import org.apache.camel.impl.DefaultCamelContext;

/** Sentetik Camel rotası. Hedef kurulumu değildir. Dış yazma yoktur. */
public class RouteLab {
    public static void main(String[] args) throws Exception {
        try (DefaultCamelContext context = new DefaultCamelContext()) {
            context.addRoutes(new RouteBuilder() {
                @Override
                public void configure() {
                    from("direct:fatura")
                        .routeId("KEO-SENTETIK")
                        .choice()
                            .when(simple("${body} contains 'SENTETIK'"))
                                .to("mock:kabul")
                            .otherwise()
                                .to("mock:red");
                }
            });
            context.start();
            MockEndpoint kabul = context.getEndpoint("mock:kabul", MockEndpoint.class);
            MockEndpoint red = context.getEndpoint("mock:red", MockEndpoint.class);
            kabul.expectedMessageCount(1);
            red.expectedMessageCount(1);
            context.createProducerTemplate().sendBody("direct:fatura", "{\"etiket\":\"SENTETIK\"}");
            context.createProducerTemplate().sendBody("direct:fatura", "{\"etiket\":\"DIGER\"}");
            kabul.assertIsSatisfied();
            red.assertIsSatisfied();
            System.out.println("CAMEL_SENTETIK_OK kabul=1 red=1 dis_yazma=false");
            context.stop();
        }
    }
}
