package tn.esprit.microservicecours.consumer;

import lombok.RequiredArgsConstructor;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.amqp.rabbit.annotation.RabbitListener;
import org.springframework.stereotype.Component;
import tn.esprit.microservicecours.config.RabbitMQConfig;
import tn.esprit.microservicecours.event.GroupesCreesMessage;
import tn.esprit.microservicecours.service.GroupesProposesService;

/**
 * Reçoit "groups.created" (ML Clustering). L'ACK part seulement si la méthode se termine sans erreur ;
 * sinon Spring réessaie, puis le message part dans la DLQ (réglages dans application.properties).
 */
@Component
@RequiredArgsConstructor
public class GroupesCreesConsumer {
    private static final Logger log = LoggerFactory.getLogger(GroupesCreesConsumer.class);

    private final GroupesProposesService service;

    @RabbitListener(queues = RabbitMQConfig.GROUPS_CREATED_QUEUE)
    public void onGroupesCrees(GroupesCreesMessage message) {
        if (message.eventId() == null || message.payload() == null || message.payload().groups() == null) {
            throw new IllegalArgumentException("Evenement groups.created incomplet");
        }
        if (message.payload().groupingRequestId() == null) {
            log.info("groups.created {} ignore : demande non creee par Course", message.eventId());
            return;
        }
        String resultat = service.traiter(message);
        log.info("groups.created {} demande={} : {}", message.eventId(),
                message.payload().groupingRequestId(), resultat);
    }
}
