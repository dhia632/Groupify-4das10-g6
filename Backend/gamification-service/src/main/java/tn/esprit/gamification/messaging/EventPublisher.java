package tn.esprit.gamification.messaging;

import lombok.extern.slf4j.Slf4j;
import org.springframework.amqp.AmqpException;
import org.springframework.amqp.rabbit.connection.CorrelationData;
import org.springframework.amqp.rabbit.core.RabbitTemplate;
import org.springframework.stereotype.Component;
import org.springframework.transaction.event.TransactionPhase;
import org.springframework.transaction.event.TransactionalEventListener;
import tn.esprit.gamification.config.GamificationProperties;
import tn.esprit.gamification.messaging.event.DomainEvents.BadgeAwarded;
import tn.esprit.gamification.messaging.event.DomainEvents.LevelUp;
import tn.esprit.gamification.messaging.event.DomainEvents.TeamPointsUpdated;
import tn.esprit.gamification.messaging.event.PlatformEvent;

/**
 * Publie les événements du service sur RabbitMQ, uniquement après le commit en base :
 * on n'annonce jamais un badge qui n'a pas été réellement enregistré.
 */
@Slf4j
@Component
public class EventPublisher {

    private final RabbitTemplate rabbitTemplate;
    private final GamificationProperties properties;

    public EventPublisher(RabbitTemplate rabbitTemplate, GamificationProperties properties) {
        this.rabbitTemplate = rabbitTemplate;
        this.properties = properties;

        // Publisher confirm : RabbitMQ confirme (ack) ou non (nack) avoir pris le message en charge.
        rabbitTemplate.setConfirmCallback((correlation, ack, cause) -> {
            String id = correlation != null ? correlation.getId() : "?";
            if (ack) {
                log.debug("RabbitMQ a confirmé l'événement {}", id);
            } else {
                log.error("RabbitMQ n'a PAS confirmé l'événement {} : {}", id, cause);
            }
        });
        // Publisher return : l'exchange a reçu le message mais aucune queue n'y est liée.
        rabbitTemplate.setReturnsCallback(returned ->
                log.warn("Événement non routable (aucune queue liée à '{}') : {}",
                        returned.getRoutingKey(), returned.getReplyText()));
    }

    @TransactionalEventListener(phase = TransactionPhase.AFTER_COMMIT, fallbackExecution = true)
    public void on(BadgeAwarded event) {
        send(RabbitConfig.BADGE_AWARDED, event);
    }

    @TransactionalEventListener(phase = TransactionPhase.AFTER_COMMIT, fallbackExecution = true)
    public void on(LevelUp event) {
        send(RabbitConfig.LEVEL_UP, event);
    }

    @TransactionalEventListener(phase = TransactionPhase.AFTER_COMMIT, fallbackExecution = true)
    public void on(TeamPointsUpdated event) {
        send(RabbitConfig.TEAM_POINTS_UPDATED, event);
    }

    private void send(String routingKey, Object payload) {
        PlatformEvent envelope = PlatformEvent.of(routingKey, payload);
        if (!properties.rabbit().publishEnabled()) {
            log.info("[profil local] Événement non publié (RabbitMQ désactivé) [{}] : {}", routingKey, payload);
            return;
        }
        try {
            rabbitTemplate.convertAndSend(properties.rabbit().exchange(), routingKey, envelope, message -> {
                message.getMessageProperties().setMessageId(envelope.eventId());
                message.getMessageProperties().setType(envelope.eventType());
                return message;
            }, new CorrelationData(envelope.eventId()));
            log.info("Événement publié [{}] id={}", routingKey, envelope.eventId());
        } catch (AmqpException ex) {
            // Les données sont déjà en base : on journalise sans annuler l'opération métier.
            // Évolution possible : pattern Outbox pour garantir la publication.
            log.error("Publication impossible [{}] : {}", routingKey, ex.getMessage());
        }
    }
}
