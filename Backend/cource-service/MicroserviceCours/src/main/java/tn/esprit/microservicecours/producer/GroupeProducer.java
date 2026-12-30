package tn.esprit.microservicecours.producer;

import org.springframework.amqp.rabbit.core.RabbitTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.event.TransactionPhase;
import org.springframework.transaction.event.TransactionalEventListener;
import tn.esprit.microservicecours.config.RabbitMQConfig;
import tn.esprit.microservicecours.event.GroupesPubliesEvent;

@Service
public class GroupeProducer {
    private final RabbitTemplate rabbitTemplate;

    public GroupeProducer(RabbitTemplate rabbitTemplate) {
        this.rabbitTemplate = rabbitTemplate;
    }

    // Envoi uniquement apres le commit en base
    @TransactionalEventListener(phase = TransactionPhase.AFTER_COMMIT)
    public void publier(GroupesPubliesEvent event) {
        rabbitTemplate.convertAndSend(RabbitMQConfig.EXCHANGE, "", event);
    }
}
