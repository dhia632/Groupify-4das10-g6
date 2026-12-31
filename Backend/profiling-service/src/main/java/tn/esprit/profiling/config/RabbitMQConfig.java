package tn.esprit.profiling.config;

import org.springframework.amqp.core.Binding;
import org.springframework.amqp.core.BindingBuilder;
import org.springframework.amqp.core.FanoutExchange;
import org.springframework.amqp.core.Queue;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

/**
 * Avec une seule queue, chaque message va à UN SEUL consommateur.
 * L'exchange fanout en donne une copie à chaque service : ML Clustering (profileQueue) et Gamification.
 */
@Configuration
public class RabbitMQConfig {

    public static final String EXCHANGE = "profils.crees";
    public static final String QUEUE_ML = "profileQueue";

    @Bean
    public FanoutExchange profilsCreesExchange() {
        return new FanoutExchange(EXCHANGE);
    }

    /** Queue déjà utilisée par ML Clustering : rien à changer de son côté. */
    @Bean
    public Queue profileQueue() {
        return new Queue(QUEUE_ML);
    }

    @Bean
    public Binding profileQueueBinding(FanoutExchange profilsCreesExchange, Queue profileQueue) {
        return BindingBuilder.bind(profileQueue).to(profilsCreesExchange);
    }
}
