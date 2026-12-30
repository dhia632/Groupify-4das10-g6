package tn.esprit.microservicecours.producer;

import lombok.RequiredArgsConstructor;
import org.springframework.amqp.rabbit.core.RabbitTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.event.TransactionPhase;
import org.springframework.transaction.event.TransactionalEventListener;
import tn.esprit.microservicecours.config.RabbitMQConfig;
import tn.esprit.microservicecours.event.PlatformEvent;

/** Même principe que GroupeProducer : on envoie seulement après le commit en base. */
@Service
@RequiredArgsConstructor
public class PlatformEventProducer {

    private final RabbitTemplate rabbitTemplate;

    @TransactionalEventListener(phase = TransactionPhase.AFTER_COMMIT)
    public void publier(PlatformEvent event) {
        // routing key = type de l'événement : chaque consommateur choisit ce qu'il écoute
        rabbitTemplate.convertAndSend(RabbitMQConfig.PLATFORM_EXCHANGE, event.eventType(), event);
    }
}
